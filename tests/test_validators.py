import pytest

from github_mcp.exceptions import ValidationError
from github_mcp.validators import (
    MAX_LIMIT,
    MAX_SEARCH_QUERY_LENGTH,
    validate_issue_number,
    validate_limit,
    validate_owner,
    validate_owner_type,
    validate_repo,
    validate_search_query,
    validate_state,
)


@pytest.mark.parametrize("value", ["octocat", "my-org", "a"])
def test_valid_owner(value):
    assert validate_owner(value) == value


@pytest.mark.parametrize("value", ["", " ", "-bad", "bad-", "a/b", "x" * 40])
def test_invalid_owner(value):
    with pytest.raises(ValidationError):
        validate_owner(value)


def test_valid_repo_and_rejects_empty_or_path():
    assert validate_repo("python-sdk") == "python-sdk"
    for value in ("", "owner/repo", "x" * 101):
        with pytest.raises(ValidationError):
            validate_repo(value)


@pytest.mark.parametrize("value", ["user", "organization"])
def test_owner_type(value):
    assert validate_owner_type(value) == value


@pytest.mark.parametrize("value", ["org", "", "USER"])
def test_invalid_owner_type(value):
    with pytest.raises(ValidationError):
        validate_owner_type(value)


@pytest.mark.parametrize("value", ["open", "closed", "all"])
def test_issue_state(value):
    assert validate_state(value) == value


def test_limit_and_issue_number_boundaries():
    assert validate_limit(1) == 1
    assert validate_limit(MAX_LIMIT) == MAX_LIMIT
    assert validate_issue_number(1) == 1
    for value in (0, MAX_LIMIT + 1, True):
        with pytest.raises(ValidationError):
            validate_limit(value)
    for value in (0, -1, True):
        with pytest.raises(ValidationError):
            validate_issue_number(value)


def test_search_query_boundaries():
    assert validate_search_query("  is:open  ") == "is:open"
    with pytest.raises(ValidationError):
        validate_search_query(" ")
    with pytest.raises(ValidationError):
        validate_search_query("x" * (MAX_SEARCH_QUERY_LENGTH + 1))
