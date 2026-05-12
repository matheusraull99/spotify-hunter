"""Thin async wrapper around the Spotify Web API.

Responsibilities:
- Inject bearer token, refresh once on 401.
- Honour 429 Retry-After with bounded exponential backoff.
- Map non-recoverable responses to SpotifyAPIError.

Pagination and exotic endpoints are intentionally not implemented — add them as the
orchestrator needs them, not speculatively.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

import httpx

from spotify_hunter.auth.flow import AuthorizationFlow
from spotify_hunter.auth.token_store import TokenSet, TokenStore
from spotify_hunter.exceptions import AuthError, SpotifyAPIError
from spotify_hunter.logging_setup import get_logger
from spotify_hunter.models import InputTrack, SpotifyTrack

_API_BASE = "https://api.spotify.com/v1"
_MAX_RETRIES = 4
_MAX_BACKOFF_SECONDS = 30.0

log = get_logger(__name__)


class SpotifyClient:
    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient,
        token_store: TokenStore,
        auth_flow: AuthorizationFlow,
    ) -> None:
        self._http = http_client
        self._store = token_store
        self._auth = auth_flow
        self._tokens: TokenSet | None = None
        self._lock = asyncio.Lock()

    async def authenticate(self, *, interactive: bool = True) -> None:
        tokens = self._store.load()
        if tokens is None:
            if not interactive:
                raise AuthError("No stored tokens. Run `spotify-hunter login` first.")
            tokens = await self._auth.authorize()
            self._store.save(tokens)
        elif tokens.is_expired():
            tokens = await self._auth.refresh(tokens.refresh_token)
            self._store.save(tokens)
        self._tokens = tokens

    async def me(self) -> dict[str, Any]:
        return await self._get_json("/me")

    async def search_track(self, track: InputTrack, *, limit: int = 5) -> list[SpotifyTrack]:
        if track.isrc:
            results = await self._search(q=f"isrc:{track.isrc}", limit=limit)
            if results:
                return results
        query = f'track:"{track.title}" artist:"{track.artist}"'
        return await self._search(q=query, limit=limit)

    async def find_or_create_playlist(self, *, name: str, public: bool = False) -> dict[str, Any]:
        user = await self.me()
        user_id = str(user["id"])
        existing = await self._find_playlist(user_id=user_id, name=name)
        if existing is not None:
            return existing
        body = {"name": name, "public": public, "description": "Curated by Spotify Hunter."}
        return await self._post_json(f"/users/{user_id}/playlists", json=body)

    async def playlist_track_uris(self, playlist_id: str) -> set[str]:
        uris: set[str] = set()
        next_url: str | None = (
            f"/playlists/{playlist_id}/tracks?fields=items(track(uri)),next&limit=100"
        )
        while next_url:
            page = await self._get_json(next_url)
            for item in page.get("items", []):
                track = (item or {}).get("track") or {}
                uri = track.get("uri")
                if uri:
                    uris.add(uri)
            next_url = _next_relative(page.get("next"))
        return uris

    async def add_tracks(self, playlist_id: str, uris: Iterable[str]) -> None:
        batch: list[str] = []
        for uri in uris:
            batch.append(uri)
            if len(batch) == 100:
                await self._post_json(f"/playlists/{playlist_id}/tracks", json={"uris": batch})
                batch.clear()
        if batch:
            await self._post_json(f"/playlists/{playlist_id}/tracks", json={"uris": batch})

    async def _search(self, *, q: str, limit: int) -> list[SpotifyTrack]:
        params = {"q": q, "type": "track", "limit": str(limit)}
        payload = await self._get_json("/search", params=params)
        items = (payload.get("tracks") or {}).get("items") or []
        return [_parse_track(item) for item in items]

    async def _find_playlist(self, *, user_id: str, name: str) -> dict[str, Any] | None:
        next_url: str | None = f"/users/{user_id}/playlists?limit=50"
        while next_url:
            page = await self._get_json(next_url)
            for item in page.get("items", []):
                if item.get("name") == name:
                    return item  # type: ignore[no-any-return]
            next_url = _next_relative(page.get("next"))
        return None

    async def _get_json(self, path: str, *, params: dict[str, str] | None = None) -> dict[str, Any]:
        return await self._request("GET", path, params=params)

    async def _post_json(self, path: str, *, json: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", path, json=json)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = path if path.startswith("http") else f"{_API_BASE}{path}"
        attempt = 0
        refreshed = False
        while True:
            await self._ensure_fresh_token()
            response = await self._http.request(
                method,
                url,
                params=params,
                json=json,
                headers=self._auth_header(),
            )
            if response.status_code == 401 and not refreshed:
                refreshed = True
                await self._force_refresh()
                continue
            if response.status_code == 429 and attempt < _MAX_RETRIES:
                wait = _retry_after_seconds(response, attempt)
                log.warning("spotify.rate_limited", wait=wait, attempt=attempt)
                await asyncio.sleep(wait)
                attempt += 1
                continue
            if 500 <= response.status_code < 600 and attempt < _MAX_RETRIES:
                wait = min(_MAX_BACKOFF_SECONDS, 2**attempt)
                log.warning(
                    "spotify.server_error",
                    status=response.status_code,
                    wait=wait,
                    attempt=attempt,
                )
                await asyncio.sleep(wait)
                attempt += 1
                continue
            if response.status_code >= 400:
                raise SpotifyAPIError(
                    response.status_code,
                    message=f"{method} {path}",
                    body=response.text,
                )
            if response.status_code == 204 or not response.content:
                return {}
            return response.json()  # type: ignore[no-any-return]

    async def _ensure_fresh_token(self) -> None:
        async with self._lock:
            if self._tokens is None:
                raise AuthError("Client not authenticated. Call `authenticate()` first.")
            if self._tokens.is_expired():
                self._tokens = await self._auth.refresh(self._tokens.refresh_token)
                self._store.save(self._tokens)

    async def _force_refresh(self) -> None:
        async with self._lock:
            assert self._tokens is not None  # _ensure_fresh_token ran before this
            self._tokens = await self._auth.refresh(self._tokens.refresh_token)
            self._store.save(self._tokens)

    def _auth_header(self) -> dict[str, str]:
        assert self._tokens is not None
        return {"Authorization": f"Bearer {self._tokens.access_token}"}


def _parse_track(item: dict[str, Any]) -> SpotifyTrack:
    artists = tuple(str(a["name"]) for a in item.get("artists", []))
    album_obj = item.get("album") or {}
    external_urls = item.get("external_urls") or {}
    external_ids = item.get("external_ids") or {}
    return SpotifyTrack(
        id=str(item["id"]),
        uri=str(item["uri"]),
        name=str(item["name"]),
        artists=artists,
        album=str(album_obj["name"]) if album_obj.get("name") else None,
        isrc=str(external_ids["isrc"]) if external_ids.get("isrc") else None,
        duration_ms=int(item["duration_ms"]) if "duration_ms" in item else None,
        explicit=bool(item.get("explicit", False)),
        url=str(external_urls["spotify"]) if external_urls.get("spotify") else None,
    )


def _next_relative(next_url: str | None) -> str | None:
    if not next_url:
        return None
    return next_url.removeprefix(_API_BASE) if next_url.startswith(_API_BASE) else next_url


def _retry_after_seconds(response: httpx.Response, attempt: int) -> float:
    header = response.headers.get("Retry-After")
    if header and header.isdigit():
        return float(min(float(header), _MAX_BACKOFF_SECONDS))
    return float(min(_MAX_BACKOFF_SECONDS, 2**attempt))
