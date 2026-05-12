from __future__ import annotations

from collections.abc import Iterator

import pytest

from spotify_hunter.models import InputTrack, SpotifyTrack


@pytest.fixture
def input_track() -> InputTrack:
    return InputTrack(artist="Caetano Veloso", title="Sozinho", source="test")


@pytest.fixture
def spotify_track() -> SpotifyTrack:
    return SpotifyTrack(
        id="abc123",
        uri="spotify:track:abc123",
        name="Sozinho",
        artists=("Caetano Veloso",),
        album="Prenda Minha",
        isrc="BRRGE9700001",
    )


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for var in (
        "SPOTIFY_CLIENT_ID",
        "SPOTIFY_REDIRECT_URI",
        "SPOTIFY_SCOPES",
        "REDIS_URL",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "test-client-id")
    yield
