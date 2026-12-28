import httpx
import pytest

from github_mcp.config import Settings
from github_mcp.exceptions import (
    AuthenticationError,
    RateLimitError,
    RequestTimeoutError,
)
from github_mcp.github_client import GitHubClient


def make_client(handler):
    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(
        transport=transport,
        base_url="https://api.github.com",
        headers={"Accept": "application/vnd.github+json"},
    )
    return GitHubClient(Settings(github_token="test-token"), http), http


@pytest.mark.asyncio
async def test_lists_and_normalizes_repositories():
    def handler(request):
        assert request.url.path == "/users/octocat/repos"
        assert request.url.params["per_page"] == "2"
        return httpx.Response(
            200,
            json=[
                {
                    "id": 7,
                    "name": "hello",
                    "full_name": "octocat/hello",
                    "owner": {"login": "octocat"},
                    "private": False,
                    "html_url": "https://github.com/octocat/hello",
                    "updated_at": "2026-01-01T00:00:00Z",
                    "unneeded": "not returned",
                }
            ],
        )

    client, http = make_client(handler)
    try:
        repositories = await client.list_repositories("octocat", "user", 2)
        assert repositories == [
            {
                "id": 7,
                "name": "hello",
                "full_name": "octocat/hello",
                "owner": "octocat",
                "private": False,
                "description": None,
                "url": "https://github.com/octocat/hello",
                "default_branch": None,
                "updated_at": "2026-01-01T00:00:00Z",
            }
        ]
    finally:
        await http.aclose()


@pytest.mark.asyncio
async def test_issues_exclude_pull_requests_and_normalize():
    def handler(request):
        return httpx.Response(
            200,
            json=[
                {
                    "number": 3,
                    "title": "Bug",
                    "state": "open",
                    "html_url": "https://github.com/o/r/issues/3",
                    "user": {"login": "octocat"},
                    "labels": [{"name": "bug"}],
                    "created_at": "today",
                    "comments": 1,
                },
                {"number": 4, "pull_request": {"url": "api"}},
            ],
        )

    client, http = make_client(handler)
    try:
        issues = await client.get_repository_issues("o", "r", "open", 10)
        assert len(issues) == 1
        assert issues[0]["number"] == 3
        assert issues[0]["labels"] == ["bug"]
    finally:
        await http.aclose()


@pytest.mark.asyncio
async def test_search_issues_and_issue_detail():
    def handler(request):
        if request.url.path == "/search/issues":
            assert request.url.params["q"] == "MCP auth"
            return httpx.Response(200, json={"items": [{"number": 10, "title": "Search hit"}]})
        return httpx.Response(
            200,
            json={"number": 10, "title": "Issue", "state": "closed", "labels": []},
        )

    client, http = make_client(handler)
    try:
        assert (await client.search_issues("MCP auth", 5))[0]["title"] == "Search hit"
        assert (await client.get_issue_details("o", "r", 10))["number"] == 10
    finally:
        await http.aclose()


@pytest.mark.asyncio
async def test_lists_pull_requests():
    def handler(request):
        assert request.url.path == "/repos/o/r/pulls"
        return httpx.Response(
            200,
            json=[{"number": 2, "title": "Feature", "state": "open", "draft": True}],
        )

    client, http = make_client(handler)
    try:
        pull_requests = await client.list_pull_requests("o", "r", "open", 10)
        assert pull_requests[0]["draft"] is True
        assert pull_requests[0]["number"] == 2
    finally:
        await http.aclose()


@pytest.mark.asyncio
async def test_authentication_and_rate_limit_errors():
    responses = iter(
        [
            httpx.Response(401),
            httpx.Response(403, headers={"X-RateLimit-Remaining": "0"}),
        ]
    )
    client, http = make_client(lambda request: next(responses))
    try:
        with pytest.raises(AuthenticationError):
            await client.get_issue_details("o", "r", 1)
        with pytest.raises(RateLimitError):
            await client.get_issue_details("o", "r", 1)
    finally:
        await http.aclose()


@pytest.mark.asyncio
async def test_timeout_is_reported_without_retrying_unboundedly():
    attempts = 0

    def handler(request):
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("private transport detail")

    client, http = make_client(handler)
    try:
        with pytest.raises(RequestTimeoutError, match="timed out"):
            await client.get_issue_details("o", "r", 1)
        assert attempts == 3
    finally:
        await http.aclose()


@pytest.mark.asyncio
async def test_retries_transient_server_errors():
    attempts = 0

    def handler(request):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503)
        return httpx.Response(200, json=[])

    client, http = make_client(handler)
    try:
        assert await client.list_pull_requests("o", "r", "open", 10) == []
        assert attempts == 3
    finally:
        await http.aclose()
