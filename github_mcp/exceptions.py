"""Application exceptions safe to return to MCP clients."""


class GitHubMCPError(Exception):
    """Base class for expected, user-safe errors."""


class ConfigurationError(GitHubMCPError):
    """Raised when server configuration is invalid."""


class ValidationError(GitHubMCPError):
    """Raised when a tool argument fails validation."""


class GitHubAPIError(GitHubMCPError):
    """Raised when GitHub returns an unsuccessful or unusable response."""


class AuthenticationError(GitHubAPIError):
    """Raised when GitHub rejects the configured credentials."""


class PermissionDeniedError(GitHubAPIError):
    """Raised when the GitHub token cannot access an operation or resource."""


class ResourceNotFoundError(GitHubAPIError):
    """Raised when a GitHub resource is missing or inaccessible."""


class RateLimitError(GitHubAPIError):
    """Raised when GitHub's rate limit prevents a request."""


class RequestTimeoutError(GitHubAPIError):
    """Raised when a GitHub API request times out."""


class ConnectionError(GitHubAPIError):
    """Raised when the GitHub API cannot be reached."""
