"""Domain exceptions. Keep the hierarchy flat — callers should pattern-match on type."""

from __future__ import annotations


class SpotifyHunterError(Exception):
    """Base for all package errors."""


class ConfigError(SpotifyHunterError):
    """Raised when required configuration is missing or invalid."""


class AuthError(SpotifyHunterError):
    """OAuth/PKCE failure, token refresh failure, or missing credentials."""


class SpotifyAPIError(SpotifyHunterError):
    """Non-recoverable Spotify Web API response."""

    def __init__(self, status_code: int, message: str, body: str | None = None) -> None:
        super().__init__(f"Spotify API {status_code}: {message}")
        self.status_code = status_code
        self.body = body


class SourceError(SpotifyHunterError):
    """Failure while loading tracks from a Source."""


class NotifierError(SpotifyHunterError):
    """Failure while delivering a notification — never fatal to a run."""
