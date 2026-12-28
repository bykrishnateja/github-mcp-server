from types import SimpleNamespace

import pytest

from github_mcp.server import (
    get_issue_details,
    get_repository_issues,
    issue_details_resource,
    list_pull_requests,
    list_repositories,
    main,
    mcp,
    prioritize_repository_issues,
    repository_issues_resource,
    search_issues,
    summarize_github_issue,
)


class FakeClient:
    async def list_repositories(self, owner, owner_type, limit):
        return [{"owner": owner, "owner_type": owner_type, "limit": limit}]

    async def get_repository_issues(self, owner, repo, state, limit):
        return [{"owner": owner, "repo": repo, "state": state, "limit": limit}]

    async def search_issues(self, query, limit):
        return [{"query": query, "limit": limit}]

    async def get_issue_details(self, owner, repo, issue_number):
        return {"owner": owner, "repo": repo, "number": issue_number}

    async def list_pull_requests(self, owner, repo, state, limit):
        return [{"owner": owner, "repo": repo, "state": state, "limit": limit}]


@pytest.fixture
def context():
    return SimpleNamespace(
        request_context=SimpleNamespace(
            lifespan_context={"github_client": FakeClient()}
        )
    )


@pytest.mark.asyncio
async def test_tools_validate_arguments_and_return_structured_data(context):
    assert (await list_repositories("octocat", ctx=context))["count"] == 1
    assert (await get_repository_issues("octocat", "repo", ctx=context))["issues"][0][
        "state"
    ] == "open"
    assert (await search_issues("is:open", ctx=context))["count"] == 1
    assert (await get_issue_details("octocat", "repo", 9, ctx=context))["number"] == 9
    assert (await list_pull_requests("octocat", "repo", ctx=context))["count"] == 1


@pytest.mark.asyncio
async def test_tool_returns_safe_validation_error(context):
    result = await get_issue_details("octocat", "repo", 0, ctx=context)
    assert result == {"error": "issue_number must be a positive integer."}


@pytest.mark.asyncio
async def test_all_five_tools_are_registered():
    tools = await mcp.list_tools()
    assert {tool.name for tool in tools} == {
        "list_repositories",
        "get_repository_issues",
        "search_issues",
        "get_issue_details",
        "list_pull_requests",
    }
    repository_tool = next(tool for tool in tools if tool.name == "list_repositories")
    assert set(repository_tool.inputSchema["properties"]) == {
        "owner",
        "owner_type",
        "limit",
    }


@pytest.mark.asyncio
async def test_resources_return_validated_github_data(context):
    issue_list = await repository_issues_resource(
        "octocat", "repo", "closed", 3, ctx=context
    )
    assert issue_list == (
        '{"issues": [{"owner": "octocat", "repo": "repo", "state": "closed", '
        '"limit": 3}], "count": 1}'
    )

    issue = await issue_details_resource("octocat", "repo", 9, ctx=context)
    assert issue == '{"owner": "octocat", "repo": "repo", "number": 9}'


def test_prompts_reference_the_matching_resources():
    assert "github://repos/octocat/repo/issues/open/5" in (
        prioritize_repository_issues("octocat", "repo", limit=5)
    )
    assert "github://repos/octocat/repo/issues/9" in summarize_github_issue(
        "octocat", "repo", 9
    )


@pytest.mark.asyncio
async def test_resources_and_prompts_are_registered():
    resource_templates = await mcp.list_resource_templates()
    assert {resource.uriTemplate for resource in resource_templates} == {
        "github://repos/{owner}/{repo}/issues/{state}/{limit}",
        "github://repos/{owner}/{repo}/issues/{issue_number}",
    }

    prompts = await mcp.list_prompts()
    assert {prompt.name for prompt in prompts} == {
        "prioritize_repository_issues",
        "summarize_github_issue",
    }


def test_main_runs_streamable_http(monkeypatch):
    transport = {}
    monkeypatch.setattr(mcp, "run", lambda **kwargs: transport.update(kwargs))

    main()

    assert transport == {"transport": "streamable-http"}
