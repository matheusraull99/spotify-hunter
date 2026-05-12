"""Runtime configuration. Loaded from environment, validated with Pydantic."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogFormat = Literal["text", "json"]
LogLevel = Literal["debug", "info", "warning", "error"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="",
        extra="ignore",
    )

    spotify_client_id: str = Field(..., description="Spotify app Client ID (PKCE — no secret).")
    spotify_redirect_uri: str = Field(default="http://127.0.0.1:8765/callback")
    spotify_scopes: str = Field(
        default="playlist-modify-private,playlist-modify-public,playlist-read-private"
    )
    spotify_token_store_path: Path | None = Field(default=None)

    redis_url: str | None = Field(default=None)
    cache_ttl_seconds: int = Field(default=86_400, ge=0)

    telegram_bot_token: str | None = Field(default=None)
    telegram_chat_id: str | None = Field(default=None)

    log_format: LogFormat = Field(default="text")
    log_level: LogLevel = Field(default="info")

    match_score_threshold: float = Field(default=0.78, ge=0.0, le=1.0)
    http_timeout_seconds: float = Field(default=15.0, gt=0.0)
    max_concurrent_searches: int = Field(default=8, ge=1, le=32)

    @field_validator("spotify_scopes")
    @classmethod
    def _scopes_not_empty(cls, v: str) -> str:
        scopes = [s.strip() for s in v.split(",") if s.strip()]
        if not scopes:
            raise ValueError("spotify_scopes must contain at least one scope")
        return ",".join(scopes)

    @property
    def scope_list(self) -> list[str]:
        return [s.strip() for s in self.spotify_scopes.split(",") if s.strip()]

    @property
    def token_path(self) -> Path:
        if self.spotify_token_store_path is not None:
            return self.spotify_token_store_path
        return Path.home() / ".spotify-hunter" / "tokens.json"

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def cache_enabled(self) -> bool:
        return bool(self.redis_url)


def load_settings() -> Settings:
    """Factory for `Settings`. Centralised so tests can monkeypatch the entry point."""
    return Settings()  # type: ignore[call-arg]
