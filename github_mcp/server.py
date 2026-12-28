"""FastMCP server exposing read-only GitHub tools over stdio."""

import json
import logging
import sys
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from github_mcp.config import load_settings
from github_mcp.exceptions import GitHubMCPError
from github_mcp.github_client import GitHubClient
from github_mcp.validators import (
    validate_issue_number,
    validate_limit,
    validate_owner,
    validate_owner_type,
    validate_repo,
    validate_search_query,
    validate_state,
)

logger = logging.getLogger("github_mcp")


@asynccontextmanager
async def lifespan(_: FastMCP):
    """Create one reusable HTTP client for the server lifetime."""
    client = GitHubClient(load_settings())
    try:
        yield {"github_client": client}
    finally:
        await client.aclose()


mcp = FastMCP("github-mcp-server", lifespan=lifespan)


def _client(ctx: Context) -> GitHubClient:
    return ctx.request_context.lifespan_context["github_client"]


@mcp.tool()
async def list_repositories(
    owner: str,
    owner_type: str = "user",
    limit: int = 10,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """List repositories for a GitHub user or organization, newest updated first."""
    try:
        result = await _client(ctx).list_repositories(
            validate_owner(owner),
            validate_owner_type(owner_type),
            validate_limit(limit),
        )
        return {"repositories": result, "count": len(result)}
    except GitHubMCPError as exc:
        logger.info("list_repositories failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
async def get_repository_issues(
    owner: str,
    repo: str,
    state: str = "open",
    limit: int = 10,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Retrieve issues for a repository; pull requests are excluded."""
    try:
        result = await _client(ctx).get_repository_issues(
            validate_owner(owner),
            validate_repo(repo),
            validate_state(state),
            validate_limit(limit),
        )
        return {"issues": result, "count": len(result)}
    except GitHubMCPError as exc:
        logger.info("get_repository_issues failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
async def search_issues(
    query: str,
    limit: int = 10,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Search GitHub issues with GitHub's issue search query syntax."""
    try:
        result = await _client(ctx).search_issues(
            validate_search_query(query),
            validate_limit(limit),
        )
        return {"issues": result, "count": len(result)}
    except GitHubMCPError as exc:
        logger.info("search_issues failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
async def get_issue_details(
    owner: str,
    repo: str,
    issue_number: int,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Retrieve details for one issue or pull request."""
    try:
        return await _client(ctx).get_issue_details(
            validate_owner(owner),
            validate_repo(repo),
            validate_issue_number(issue_number),
        )
    except GitHubMCPError as exc:
        logger.info("get_issue_details failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
async def list_pull_requests(
    owner: str,
    repo: str,
    state: str = "open",
    limit: int = 10,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """List pull requests for a repository by open, closed, or all state."""
    try:
        result = await _client(ctx).list_pull_requests(
            validate_owner(owner),
            validate_repo(repo),
            validate_state(state),
            validate_limit(limit),
        )
        return {"pull_requests": result, "count": len(result)}
    except GitHubMCPError as exc:
        logger.info("list_pull_requests failed: %s", exc)
        return {"error": str(exc)}


@mcp.resource(
    "github://repos/{owner}/{repo}/issues/{state}/{limit}",
    name="repository_issues",
    description="Read normalized issues from a GitHub repository.",
    mime_type="application/json",
)
async def repository_issues_resource(
    owner: str,
    repo: str,
    state: str,
    limit: int,
    *,
    ctx: Context,
) -> str:
    """Expose repository issues as a JSON MCP resource."""
    result = await _client(ctx).get_repository_issues(
        validate_owner(owner),
        validate_repo(repo),
        validate_state(state),
        validate_limit(limit),
    )
    return json.dumps({"issues": result, "count": len(result)})


@mcp.resource(
    "github://repos/{owner}/{repo}/issues/{issue_number}",
    name="issue_details",
    description="Read normalized details for a GitHub issue or pull request.",
    mime_type="application/json",
)
async def issue_details_resource(
    owner: str,
    repo: str,
    issue_number: int,
    *,
    ctx: Context,
) -> str:
    """Expose one issue or pull request as a JSON MCP resource."""
    result = await _client(ctx).get_issue_details(
        validate_owner(owner),
        validate_repo(repo),
        validate_issue_number(issue_number),
    )
    return json.dumps(result)


@mcp.prompt(
    name="prioritize_repository_issues",
    description="Prioritize a repository's issues using their labels and update times.",
)
def prioritize_repository_issues(
    owner: str,
    repo: str,
    state: str = "open",
    limit: int = 20,
) -> str:
    """Create a prompt that directs the model to the repository issues resource."""
    owner = validate_owner(owner)
    repo = validate_repo(repo)
    state = validate_state(state)
    limit = validate_limit(limit)
    return (
        f"Read github://repos/{owner}/{repo}/issues/{state}/{limit}. "
        "Group the issues by likely urgency using their labels and updated_at "
        "values. Explain the evidence for each priority, flag stale items, and "
        "avoid inferring details that are not present in the resource."
    )


@mcp.prompt(
    name="summarize_github_issue",
    description="Summarize one GitHub issue or pull request from its resource.",
)
def summarize_github_issue(owner: str, repo: str, issue_number: int) -> str:
    """Create a prompt that directs the model to one issue details resource."""
    owner = validate_owner(owner)
    repo = validate_repo(repo)
    issue_number = validate_issue_number(issue_number)
    return (
        f"Read github://repos/{owner}/{repo}/issues/{issue_number}. "
        "Summarize its title, state, labels, author, timestamps, and comment "
        "count. State what the resource does not tell you, and suggest concise "
        "next steps without assuming issue details that are not provided."
    )


def main() -> None:
    """Run the MCP server over Streamable HTTP."""
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    # For clients that launch this process over stdio, use:
    # mcp.run(transport="stdio")
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
