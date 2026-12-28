"""Asynchronous, read-only client for the GitHub REST API."""

import asyncio
import math
import time
from typing import Any
from urllib.parse import quote

import httpx

from github_mcp.config import Settings
from github_mcp.exceptions import (
    AuthenticationError,
    ConnectionError,
    GitHubAPIError,
    PermissionDeniedError,
    RateLimitError,
    RequestTimeoutError,
    ResourceNotFoundError,
)

MAX_RETRIES = 2
MAX_RETRY_DELAY_SECONDS = 2.0
PAGE_SIZE = 100


class GitHubClient:
    """Read-only GitHub API client with bounded transient retries."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "github-mcp-server",
        }
        if settings.github_token:
            headers["Authorization"] = f"Bearer {settings.github_token}"

        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=settings.api_base,
            headers=headers,
            timeout=httpx.Timeout(settings.request_timeout),
        )

    async def aclose(self) -> None:
        """Close the HTTP session if this client created it."""
        if self._owns_client:
            await self._http.aclose()

    async def list_repositories(
        self, owner: str, owner_type: str, limit: int
    ) -> list[dict[str, Any]]:
        """List repositories belonging to a user or organization."""
        path = (
            f"/users/{quote(owner, safe='')}/repos"
            if owner_type == "user"
            else f"/orgs/{quote(owner, safe='')}/repos"
        )
        return await self._list_pages(path, {"sort": "updated", "direction": "desc"}, limit, "repository")

    async def get_repository_issues(
        self, owner: str, repo: str, state: str, limit: int
    ) -> list[dict[str, Any]]:
        """List issues in a repository, excluding pull requests."""
        path = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/issues"
        records = await self._list_pages(path, {"state": state}, limit, "issue")
        return [record for record in records if not record["is_pull_request"]]

    async def search_issues(self, query: str, limit: int) -> list[dict[str, Any]]:
        """Search GitHub issues using the Search API."""
        results: list[dict[str, Any]] = []
        pages = math.ceil(limit / PAGE_SIZE)
        for page in range(1, pages + 1):
            remaining = limit - len(results)
            data = await self._request_json(
                "GET",
                "/search/issues",
                params={
                    "q": query,
                    "per_page": min(PAGE_SIZE, remaining),
                    "page": page,
                },
            )
            items = data.get("items", [])
            results.extend(self._normalize_issue(item) for item in items)
            if len(items) < min(PAGE_SIZE, remaining):
                break
        return results[:limit]

    async def get_issue_details(
        self, owner: str, repo: str, issue_number: int
    ) -> dict[str, Any]:
        """Retrieve one issue or pull request by number."""
        path = (
            f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
            f"/issues/{issue_number}"
        )
        return self._normalize_issue(await self._request_json("GET", path))

    async def list_pull_requests(
        self, owner: str, repo: str, state: str, limit: int
    ) -> list[dict[str, Any]]:
        """List pull requests in a repository."""
        path = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/pulls"
        return await self._list_pages(path, {"state": state, "sort": "updated"}, limit, "pull_request")

    async def _list_pages(
        self,
        path: str,
        extra_params: dict[str, str],
        limit: int,
        resource_type: str,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        pages = math.ceil(limit / PAGE_SIZE)
        normalizer = (
            self._normalize_repository
            if resource_type == "repository"
            else self._normalize_pull_request
            if resource_type == "pull_request"
            else self._normalize_issue
        )
        for page in range(1, pages + 1):
            remaining = limit - len(results)
            data = await self._request_json(
                "GET",
                path,
                params={
                    **extra_params,
                    "per_page": min(PAGE_SIZE, remaining),
                    "page": page,
                },
            )
            results.extend(normalizer(item) for item in data)
            if len(data) < min(PAGE_SIZE, remaining):
                break
        return results[:limit]

    async def _request_json(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = await self._http.request(method, path, params=params)
            except httpx.TimeoutException as exc:
                if attempt < MAX_RETRIES:
                    await asyncio.sleep(0.1 * (attempt + 1))
                    continue
                raise RequestTimeoutError("GitHub API request timed out.") from exc
            except httpx.RequestError as exc:
                if attempt < MAX_RETRIES:
                    await asyncio.sleep(0.1 * (attempt + 1))
                    continue
                raise ConnectionError("Could not connect to the GitHub API.") from exc

            if response.is_success:
                try:
                    return response.json()
                except ValueError as exc:
                    raise GitHubAPIError("GitHub returned an invalid response.") from exc

            retry_delay = self._retry_delay(response)
            is_transient = response.status_code >= 500 or response.status_code == 429
            is_rate_limited = response.status_code == 403 and (
                response.headers.get("X-RateLimit-Remaining") == "0"
                or "Retry-After" in response.headers
            )
            if is_rate_limited:
                is_transient = True
            if (
                is_transient
                and attempt < MAX_RETRIES
                and retry_delay is not None
                and retry_delay <= MAX_RETRY_DELAY_SECONDS
            ):
                await asyncio.sleep(retry_delay)
                continue
            self._raise_for_status(response)

        raise GitHubAPIError("GitHub API request failed.")

    @staticmethod
    def _retry_delay(response: httpx.Response) -> float | None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                delay = float(retry_after)
                return max(0.0, delay)
            except ValueError:
                pass

        reset = response.headers.get("X-RateLimit-Reset")
        if reset and response.headers.get("X-RateLimit-Remaining") == "0":
            try:
                return max(0.0, float(reset) - time.time())
            except ValueError:
                pass

        if response.status_code >= 500:
            return 0.1
        return None

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        status = response.status_code
        if status == 401:
            raise AuthenticationError("GitHub rejected the configured credentials.")
        if status == 403:
            if (
                response.headers.get("X-RateLimit-Remaining") == "0"
                or "Retry-After" in response.headers
            ):
                raise RateLimitError("GitHub API rate limit exceeded.")
            raise PermissionDeniedError("GitHub denied access to this resource.")
        if status == 404:
            raise ResourceNotFoundError(
                "GitHub resource was not found or is not accessible."
            )
        if status in (429,):
            raise RateLimitError("GitHub API rate limit exceeded.")
        if status == 422:
            raise GitHubAPIError("GitHub rejected the request as invalid.")
        if status >= 500:
            raise GitHubAPIError("GitHub is temporarily unavailable.")
        raise GitHubAPIError(f"GitHub API returned HTTP {status}.")

    @staticmethod
    def _normalize_repository(repository: dict[str, Any]) -> dict[str, Any]:
        owner = repository.get("owner") or {}
        return {
            "id": repository.get("id"),
            "name": repository.get("name"),
            "full_name": repository.get("full_name"),
            "owner": owner.get("login"),
            "private": repository.get("private"),
            "description": repository.get("description"),
            "url": repository.get("html_url"),
            "default_branch": repository.get("default_branch"),
            "updated_at": repository.get("updated_at"),
        }

    @staticmethod
    def _normalize_issue(issue: dict[str, Any]) -> dict[str, Any]:
        user = issue.get("user") or {}
        labels = issue.get("labels") or []
        return {
            "number": issue.get("number"),
            "title": issue.get("title"),
            "state": issue.get("state"),
            "url": issue.get("html_url"),
            "author": user.get("login"),
            "labels": [
                label.get("name") if isinstance(label, dict) else label
                for label in labels
            ],
            "created_at": issue.get("created_at"),
            "updated_at": issue.get("updated_at"),
            "comments": issue.get("comments"),
            "is_pull_request": "pull_request" in issue,
        }

    @staticmethod
    def _normalize_pull_request(pull_request: dict[str, Any]) -> dict[str, Any]:
        user = pull_request.get("user") or {}
        return {
            "number": pull_request.get("number"),
            "title": pull_request.get("title"),
            "state": pull_request.get("state"),
            "url": pull_request.get("html_url"),
            "author": user.get("login"),
            "draft": pull_request.get("draft", False),
            "created_at": pull_request.get("created_at"),
            "updated_at": pull_request.get("updated_at"),
        }
