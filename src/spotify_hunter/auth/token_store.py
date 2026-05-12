"""File-backed OAuth token persistence."""

from __future__ import annotations

import json
import os
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field


class TokenSet(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    scope: str = ""
    expires_at: datetime

    @classmethod
    def from_response(
        cls, payload: dict[str, object], previous: TokenSet | None = None
    ) -> TokenSet:
        access = str(payload["access_token"])
        # Spotify omits refresh_token on refresh responses sometimes — reuse previous.
        refresh = str(payload.get("refresh_token") or (previous.refresh_token if previous else ""))
        if not refresh:
            raise ValueError("refresh_token missing from response and no previous token to reuse")
        raw_expires = payload.get("expires_in", 3600)
        expires_in = int(raw_expires) if isinstance(raw_expires, (int, str)) else 3600
        return cls(
            access_token=access,
            refresh_token=refresh,
            token_type=str(payload.get("token_type", "Bearer")),
            scope=str(payload.get("scope", "")),
            expires_at=datetime.now(tz=UTC) + timedelta(seconds=expires_in),
        )

    def is_expired(self, *, leeway_seconds: int = 60) -> bool:
        return datetime.now(tz=UTC) >= self.expires_at - timedelta(seconds=leeway_seconds)


class TokenStore(BaseModel):
    """Reads and writes a single TokenSet to a JSON file with 0600 perms."""

    path: Path = Field(...)

    def load(self) -> TokenSet | None:
        if not self.path.exists():
            return None
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return TokenSet.model_validate(raw)

    def save(self, tokens: TokenSet) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(tokens.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
        # POSIX-only; on Windows the call is harmless but does nothing useful.
        if os.name == "posix":
            os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
