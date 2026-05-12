from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
import respx

from spotify_hunter.auth.flow import AuthorizationFlow
from spotify_hunter.auth.token_store import TokenSet, TokenStore
from spotify_hunter.exceptions import SpotifyAPIError
from spotify_hunter.models import InputTrack
from spotify_hunter.spotify.client import SpotifyClient


@pytest.fixture
def token_store(tmp_path: Path) -> TokenStore:
    store = TokenStore(path=tmp_path / "tokens.json")
    store.save(
        TokenSet(
            access_token="ACCESS",
            refresh_token="REFRESH",
            scope="playlist-modify-private",
            expires_at=datetime.now(tz=timezone.utc) + timedelta(hours=1),
        )
    )
    return store


@pytest.fixture
def auth_flow() -> AuthorizationFlow:
    flow = AuthorizationFlow.__new__(AuthorizationFlow)
    flow.refresh = AsyncMock(  # type: ignore[method-assign]
        return_value=TokenSet(
            access_token="REFRESHED",
            refresh_token="REFRESH",
            scope="x",
            expires_at=datetime.now(tz=timezone.utc) + timedelta(hours=1),
        )
    )
    return flow


@pytest.mark.respx(base_url="https://api.spotify.com/v1")
async def test_search_track_uses_isrc_when_present(
    respx_mock: respx.MockRouter, token_store: TokenStore, auth_flow: AuthorizationFlow
) -> None:
    respx_mock.get("/search", params={"q": "isrc:USRC17600001", "type": "track", "limit": "5"}).mock(
        return_value=httpx.Response(
            200,
            json={
                "tracks": {
                    "items": [
                        {
                            "id": "abc",
                            "uri": "spotify:track:abc",
                            "name": "Time",
                            "artists": [{"name": "Pink Floyd"}],
                            "album": {"name": "Dark Side"},
                            "duration_ms": 421000,
                            "explicit": False,
                            "external_urls": {"spotify": "https://open.spotify.com/track/abc"},
                            "external_ids": {"isrc": "USRC17600001"},
                        }
                    ]
                }
            },
        )
    )

    async with httpx.AsyncClient() as http:
        client = SpotifyClient(http_client=http, token_store=token_store, auth_flow=auth_flow)
        await client.authenticate(interactive=False)
        track = InputTrack(artist="Pink Floyd", title="Time", isrc="USRC17600001", source="t")
        results = await client.search_track(track)

    assert len(results) == 1
    assert results[0].isrc == "USRC17600001"


@pytest.mark.respx(base_url="https://api.spotify.com/v1")
async def test_refreshes_once_on_401(
    respx_mock: respx.MockRouter, token_store: TokenStore, auth_flow: AuthorizationFlow
) -> None:
    route = respx_mock.get("/me").mock(
        side_effect=[
            httpx.Response(401, json={"error": {"status": 401, "message": "expired"}}),
            httpx.Response(200, json={"id": "user-1"}),
        ]
    )

    async with httpx.AsyncClient() as http:
        client = SpotifyClient(http_client=http, token_store=token_store, auth_flow=auth_flow)
        await client.authenticate(interactive=False)
        me = await client.me()

    assert me == {"id": "user-1"}
    assert route.call_count == 2
    auth_flow.refresh.assert_awaited_once()  # type: ignore[attr-defined]


@pytest.mark.respx(base_url="https://api.spotify.com/v1")
async def test_raises_spotify_api_error_on_4xx(
    respx_mock: respx.MockRouter, token_store: TokenStore, auth_flow: AuthorizationFlow
) -> None:
    respx_mock.get("/me").mock(return_value=httpx.Response(404, text="nope"))
    async with httpx.AsyncClient() as http:
        client = SpotifyClient(http_client=http, token_store=token_store, auth_flow=auth_flow)
        await client.authenticate(interactive=False)
        with pytest.raises(SpotifyAPIError) as exc_info:
            await client.me()
    assert exc_info.value.status_code == 404
