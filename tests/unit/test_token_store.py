from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from spotify_hunter.auth.token_store import TokenSet, TokenStore


def _make_tokens(**overrides: object) -> TokenSet:
    base: dict[str, object] = {
        "access_token": "access",
        "refresh_token": "refresh",
        "scope": "playlist-modify-private",
        "expires_at": datetime.now(tz=timezone.utc) + timedelta(seconds=3600),
    }
    base.update(overrides)
    return TokenSet.model_validate(base)


def test_save_then_load_roundtrip(tmp_path: Path) -> None:
    store = TokenStore(path=tmp_path / "nested" / "tokens.json")
    tokens = _make_tokens()
    store.save(tokens)
    loaded = store.load()
    assert loaded == tokens


def test_load_returns_none_when_missing(tmp_path: Path) -> None:
    assert TokenStore(path=tmp_path / "missing.json").load() is None


def test_is_expired_uses_leeway() -> None:
    almost_expired = _make_tokens(
        expires_at=datetime.now(tz=timezone.utc) + timedelta(seconds=30)
    )
    assert almost_expired.is_expired(leeway_seconds=60)
    assert not almost_expired.is_expired(leeway_seconds=10)


def test_clear_removes_file(tmp_path: Path) -> None:
    store = TokenStore(path=tmp_path / "tokens.json")
    store.save(_make_tokens())
    store.clear()
    assert not store.path.exists()


def test_from_response_reuses_refresh_token() -> None:
    previous = _make_tokens(refresh_token="OLD")
    new = TokenSet.from_response(
        {"access_token": "NEW", "expires_in": 3600, "scope": "x"}, previous=previous
    )
    assert new.refresh_token == "OLD"


def test_from_response_requires_refresh_token_when_no_previous() -> None:
    with pytest.raises(ValueError, match="refresh_token missing"):
        TokenSet.from_response({"access_token": "NEW", "expires_in": 3600})
