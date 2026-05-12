"""Top-level pipeline. The CLI builds an Orchestrator and calls `run`."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

from spotify_hunter.exceptions import NotifierError, SpotifyAPIError
from spotify_hunter.logging_setup import get_logger
from spotify_hunter.models import InputTrack, MatchResult, MatchStatus, RunReport
from spotify_hunter.notifiers.base import Notifier
from spotify_hunter.sources.base import Source
from spotify_hunter.spotify.client import SpotifyClient
from spotify_hunter.spotify.matcher import TrackMatcher

log = get_logger(__name__)


@dataclass(slots=True)
class Orchestrator:
    client: SpotifyClient
    matcher: TrackMatcher
    source: Source
    notifiers: list[Notifier]
    playlist_name: str
    public_playlist: bool = False
    dry_run: bool = False
    include_low_confidence: bool = False
    max_concurrency: int = 8

    async def run(self) -> RunReport:
        started = datetime.now(tz=timezone.utc)
        tracks = await self.source.load()
        log.info("orchestrator.loaded", source=self.source.name, count=len(tracks))

        results = await self._match_all(tracks)

        playlist_id: str | None = None
        playlist_url: str | None = None
        added_uris: tuple[str, ...] = ()
        already_present: tuple[str, ...] = ()

        if not self.dry_run:
            playlist = await self.client.find_or_create_playlist(
                name=self.playlist_name, public=self.public_playlist
            )
            playlist_id = str(playlist["id"])
            playlist_url = (playlist.get("external_urls") or {}).get("spotify")
            existing = await self.client.playlist_track_uris(playlist_id)
            to_add, present = self._select_uris(results, existing)
            if to_add:
                await self.client.add_tracks(playlist_id, to_add)
            added_uris = tuple(to_add)
            already_present = tuple(present)

        report = RunReport(
            started_at=started,
            finished_at=datetime.now(tz=timezone.utc),
            source_label=self.source.name,
            playlist_id=playlist_id,
            playlist_name=self.playlist_name,
            playlist_url=playlist_url,
            dry_run=self.dry_run,
            results=results,
            added_uris=added_uris,
            already_present_uris=already_present,
        )

        await self._notify(report)
        return report

    async def _match_all(self, tracks: list[InputTrack]) -> list[MatchResult]:
        sem = asyncio.Semaphore(self.max_concurrency)

        async def _one(track: InputTrack) -> MatchResult:
            async with sem:
                try:
                    candidates = await self.client.search_track(track)
                except SpotifyAPIError as exc:
                    log.warning("orchestrator.search_failed", track=track.display, error=str(exc))
                    return MatchResult(
                        input=track, spotify=None, status=MatchStatus.ERROR, reason=str(exc)
                    )
                return self.matcher.match(track, candidates)

        return await asyncio.gather(*(_one(t) for t in tracks))

    def _select_uris(
        self, results: list[MatchResult], existing: set[str]
    ) -> tuple[list[str], list[str]]:
        accept_statuses = {MatchStatus.MATCHED}
        if self.include_low_confidence:
            accept_statuses.add(MatchStatus.LOW_CONFIDENCE)

        to_add: list[str] = []
        already_present: list[str] = []
        seen: set[str] = set()
        for r in results:
            if r.status not in accept_statuses or r.spotify is None:
                continue
            uri = r.spotify.uri
            if uri in existing:
                already_present.append(uri)
                continue
            if uri in seen:
                continue
            seen.add(uri)
            to_add.append(uri)
        return to_add, already_present

    async def _notify(self, report: RunReport) -> None:
        for notifier in self.notifiers:
            try:
                await notifier.send(report)
            except NotifierError as exc:
                log.warning("notifier.failed", notifier=notifier.name, error=str(exc))
            except Exception as exc:  # noqa: BLE001 — notifiers must never crash a run
                log.warning("notifier.unexpected", notifier=notifier.name, error=repr(exc))
