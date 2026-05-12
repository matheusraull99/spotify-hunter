from __future__ import annotations

import pytest

from spotify_hunter.models import InputTrack, MatchStatus, SpotifyTrack
from spotify_hunter.spotify.matcher import TrackMatcher, normalize


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Beyoncé", "beyonce"),
        ("Song Title (Remastered 2011)", "song title"),
        ("Song Title - Remaster", "song title"),
        ("Track (feat. Someone)", "track"),
        ("Artist feat. Other", "artist"),
        ("  Multiple   Spaces  ", "multiple spaces"),
        ("Café — Açúcar!", "cafe acucar"),
    ],
)
def test_normalize(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


def test_isrc_match_wins_even_with_low_fuzzy_score() -> None:
    matcher = TrackMatcher()
    track = InputTrack(artist="X", title="Y", isrc="USRC17600001", source="t")
    candidates = [
        SpotifyTrack(
            id="1",
            uri="spotify:track:1",
            name="Totally Different",
            artists=("Different Artist",),
            isrc="USRC17600001",
        )
    ]
    result = matcher.match(track, candidates)
    assert result.status == MatchStatus.MATCHED
    assert result.score == 1.0
    assert result.reason == "isrc"


def test_no_candidates_yields_not_found() -> None:
    matcher = TrackMatcher()
    track = InputTrack(artist="A", title="B", source="t")
    result = matcher.match(track, [])
    assert result.status == MatchStatus.NOT_FOUND
    assert result.spotify is None


def test_strong_fuzzy_match_passes_threshold() -> None:
    matcher = TrackMatcher(threshold=0.8)
    track = InputTrack(artist="The Beatles", title="Here Comes the Sun", source="t")
    candidates = [
        SpotifyTrack(
            id="1",
            uri="spotify:track:1",
            name="Here Comes the Sun - Remastered 2009",
            artists=("The Beatles",),
        )
    ]
    result = matcher.match(track, candidates)
    assert result.status == MatchStatus.MATCHED
    assert result.score >= 0.8


def test_weak_match_falls_below_threshold() -> None:
    matcher = TrackMatcher(threshold=0.9)
    track = InputTrack(artist="Foo", title="Bar", source="t")
    candidates = [
        SpotifyTrack(id="1", uri="spotify:track:1", name="Completely Other", artists=("Nobody",))
    ]
    result = matcher.match(track, candidates)
    assert result.status == MatchStatus.LOW_CONFIDENCE


def test_picks_highest_scoring_candidate() -> None:
    matcher = TrackMatcher()
    track = InputTrack(artist="Pink Floyd", title="Time", source="t")
    candidates = [
        SpotifyTrack(id="1", uri="spotify:track:1", name="Time Goes By", artists=("Other Band",)),
        SpotifyTrack(id="2", uri="spotify:track:2", name="Time", artists=("Pink Floyd",)),
    ]
    result = matcher.match(track, candidates)
    assert result.spotify is not None
    assert result.spotify.id == "2"


def test_weights_must_sum_to_one() -> None:
    with pytest.raises(ValueError, match=r"must sum to 1\.0"):
        TrackMatcher(artist_weight=0.7, title_weight=0.7)
