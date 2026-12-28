"""Environment-based configuration."""

from dataclasses import dataclass
from os import environ
from urllib.parse import urlsplit

from dotenv import load_dotenv

from github_mcp.exceptions import ConfigurationError

DEFAULT_API_BASE = "https://api.github.com"
REQUEST_TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the GitHub API client."""

    github_token: str | None
    api_base: str = DEFAULT_API_BASE
    request_timeout: float = REQUEST_TIMEOUT_SECONDS


def load_settings() -> Settings:
    """Load and validate settings from the environment and optional .env file."""
    load_dotenv()
    token = environ.get("GITHUB_TOKEN", "").strip() or None
    api_base = environ.get("GITHUB_API_BASE", DEFAULT_API_BASE).strip().rstrip("/")
    try:
        parsed = urlsplit(api_base)
        valid_api_base = (
            parsed.scheme == "https"
            and parsed.hostname == "api.github.com"
            and parsed.username is None
            and parsed.password is None
            and parsed.port is None
            and parsed.path in ("", "/")
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        valid_api_base = False

    if not valid_api_base:
        raise ConfigurationError(
            "GITHUB_API_BASE must be the HTTPS GitHub REST API host "
            "(https://api.github.com)."
        )

    return Settings(github_token=token, api_base=api_base)
