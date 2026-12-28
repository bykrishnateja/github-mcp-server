"""Reusable validation for MCP tool arguments."""

import re
from typing import Literal

from github_mcp.exceptions import ValidationError

OwnerType = Literal["user", "organization"]
IssueState = Literal["open", "closed", "all"]
MAX_LIMIT = 500
MAX_SEARCH_QUERY_LENGTH = 256
_OWNER_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


def validate_owner(owner: str) -> str:
    """Validate a GitHub user or organization login."""
    if not isinstance(owner, str) or not _OWNER_PATTERN.fullmatch(owner):
        raise ValidationError(
            "Owner must be a non-empty GitHub username or organization name."
        )
    return owner


def validate_repo(repo: str) -> str:
    """Validate a repository name."""
    if not isinstance(repo, str) or not _REPO_PATTERN.fullmatch(repo):
        raise ValidationError(
            "Repository must be a non-empty name of at most 100 valid characters."
        )
    return repo


def validate_owner_type(owner_type: str) -> OwnerType:
    """Validate the repository owner category."""
    if owner_type not in ("user", "organization"):
        raise ValidationError("owner_type must be 'user' or 'organization'.")
    return owner_type  # type: ignore[return-value]


def validate_state(state: str) -> IssueState:
    """Validate a repository issue or pull request state."""
    if state not in ("open", "closed", "all"):
        raise ValidationError("state must be 'open', 'closed' or 'all'.")
    return state  # type: ignore[return-value]


def validate_issue_number(issue_number: int) -> int:
    """Validate a positive GitHub issue number."""
    if isinstance(issue_number, bool) or not isinstance(issue_number, int) or issue_number < 1:
        raise ValidationError("issue_number must be a positive integer.")
    return issue_number


def validate_limit(limit: int) -> int:
    """Validate the requested result count."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        raise ValidationError(f"limit must be an integer between 1 and {MAX_LIMIT}.")
    return limit


def validate_search_query(query: str) -> str:
    """Validate a GitHub issue search query."""
    if not isinstance(query, str) or not query.strip():
        raise ValidationError("query must not be empty.")
    if len(query) > MAX_SEARCH_QUERY_LENGTH:
        raise ValidationError(
            f"query must be at most {MAX_SEARCH_QUERY_LENGTH} characters."
        )
    return query.strip()
