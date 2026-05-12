from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import AsyncMock

import pytest

from spotify_hunter.models import InputTrack, MatchResult, MatchStatus, SpotifyTrack
from spotify_hunter.orchestrator import Orchestrator
from spotify_hunter.spotify.matcher import TrackMatcher


@dataclass(slots=True)
class _StaticSource:
    tracks: list[InputTrack]
    name: str = "static"

    async def load(self) -> list[InputTrack]:
        return self.tracks


def _spotify(uri: str, name: str = "Song", artists: tuple[str, ...] = ("Artist",)) -> SpotifyTrack:
    return SpotifyTrack(id=uri.split(":")[-1], uri=uri, name=name, artists=artists)


async def test_dry_run_skips_playlist_writes() -> None:
    track = InputTrack(artist="Caetano Veloso", title="Sozinho", source="static")
    client = AsyncMock()
    client.search_track = AsyncMock(
        return_value=[_spotify("spotify:track:1", "Sozinho", ("Caetano Veloso",))]
    )

    orchestrator = Orchestrator(
        client=client,
        matcher=TrackMatcher(),
        source=_StaticSource(tracks=[track]),
        notifiers=[],
        playlist_name="My List",
        dry_run=True,
    )
    report = await orchestrator.run()

    client.find_or_create_playlist.assert_not_called()
    client.add_tracks.assert_not_called()
    assert report.dry_run is True
    assert report.total == 1


async def test_does_not_re_add_existing_tracks() -> None:
    track = InputTrack(artist="Caetano Veloso", title="Sozinho", source="static")
    spotify = _spotify("spotify:track:1", "Sozinho", ("Caetano Veloso",))
    client = AsyncMock()
    client.search_track = AsyncMock(return_value=[spotify])
    client.find_or_create_playlist = AsyncMock(
        return_value={
            "id": "PL1",
            "external_urls": {"spotify": "https://open.spotify.com/playlist/PL1"},
        }
    )
    client.playlist_track_uris = AsyncMock(return_value={"spotify:track:1"})
    client.add_tracks = AsyncMock()

    orchestrator = Orchestrator(
        client=client,
        matcher=TrackMatcher(),
        source=_StaticSource(tracks=[track]),
        notifiers=[],
        playlist_name="My List",
    )
    report = await orchestrator.run()

    client.add_tracks.assert_not_called()
    assert report.added_uris == ()
    assert report.already_present_uris == ("spotify:track:1",)


async def test_low_confidence_excluded_by_default() -> None:
    track = InputTrack(artist="Caetano Veloso", title="Sozinho", source="static")
    poor_match = _spotify("spotify:track:99", "Completely Other", ("Nobody",))
    client = AsyncMock()
    client.search_track = AsyncMock(return_value=[poor_match])
    client.find_or_create_playlist = AsyncMock(return_value={"id": "PL1", "external_urls": {}})
    client.playlist_track_uris = AsyncMock(return_value=set())
    client.add_tracks = AsyncMock()

    orchestrator = Orchestrator(
        client=client,
        matcher=TrackMatcher(threshold=0.95),
        source=_StaticSource(tracks=[track]),
        notifiers=[],
        playlist_name="My List",
    )
    report = await orchestrator.run()

    assert report.results[0].status == MatchStatus.LOW_CONFIDENCE
    client.add_tracks.assert_not_called()


async def test_notifier_failure_does_not_crash_run() -> None:
    track = InputTrack(artist="A", title="B", source="static")
    client = AsyncMock()
    client.search_track = AsyncMock(return_value=[])

    broken = AsyncMock()
    broken.name = "broken"
    broken.send = AsyncMock(side_effect=RuntimeError("boom"))

    orchestrator = Orchestrator(
        client=client,
        matcher=TrackMatcher(),
        source=_StaticSource(tracks=[track]),
        notifiers=[broken],
        playlist_name="My List",
        dry_run=True,
    )
    report = await orchestrator.run()  # must not raise
    assert report.results[0].status == MatchStatus.NOT_FOUND


def test_match_result_helpers_partition_by_status() -> None:
    matched = MatchResult(
        input=InputTrack(artist="A", title="B", source="s"),
        spotify=_spotify("spotify:track:1"),
        status=MatchStatus.MATCHED,
        score=0.9,
    )
    miss = MatchResult(
        input=InputTrack(artist="C", title="D", source="s"),
        spotify=None,
        status=MatchStatus.NOT_FOUND,
    )
    from spotify_hunter.models import RunReport

    report = RunReport.now(
        source_label="s",
        playlist_id=None,
        playlist_name="X",
        dry_run=True,
        results=[matched, miss],
    )
    assert report.matched == [matched]
    assert report.misses == [miss]


@pytest.mark.parametrize("dry_run", [True, False])
def test_orchestrator_is_constructible(dry_run: bool) -> None:
    # Smoke check — guards against signature drift breaking the CLI.
    Orchestrator(
        client=AsyncMock(),
        matcher=TrackMatcher(),
        source=_StaticSource(tracks=[]),
        notifiers=[],
        playlist_name="X",
        dry_run=dry_run,
    )
