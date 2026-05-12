"""Domain models. Immutable, hashable where useful, and free of I/O."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class MatchStatus(StrEnum):
    MATCHED = "matched"
    LOW_CONFIDENCE = "low_confidence"
    NOT_FOUND = "not_found"
    ERROR = "error"


class InputTrack(BaseModel):
    """A track as provided by a source — pre-matching."""

    model_config = ConfigDict(frozen=True)

    artist: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    album: str | None = None
    isrc: str | None = None
    source: str = Field(..., description="Identifier of the source that produced this row.")

    @property
    def display(self) -> str:
        return f"{self.artist} — {self.title}"


class SpotifyTrack(BaseModel):
    """A track resolved on Spotify."""

    model_config = ConfigDict(frozen=True)

    id: str
    uri: str
    name: str
    artists: tuple[str, ...]
    album: str | None = None
    isrc: str | None = None
    duration_ms: int | None = None
    explicit: bool = False
    url: str | None = None


class MatchResult(BaseModel):
    """Outcome of matching one InputTrack against Spotify."""

    input: InputTrack
    spotify: SpotifyTrack | None
    status: MatchStatus
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    reason: str | None = None


class RunReport(BaseModel):
    """End-of-run summary, suitable for serialising to JSON or rendering in notifiers."""

    started_at: datetime
    finished_at: datetime
    source_label: str
    playlist_id: str | None
    playlist_name: str
    playlist_url: str | None = None
    dry_run: bool
    results: list[MatchResult]
    added_uris: tuple[str, ...] = ()
    already_present_uris: tuple[str, ...] = ()

    @classmethod
    def now(cls, **kwargs: object) -> RunReport:
        ts = datetime.now(tz=timezone.utc)
        return cls(started_at=ts, finished_at=ts, **kwargs)  # type: ignore[arg-type]

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def matched(self) -> list[MatchResult]:
        return [r for r in self.results if r.status == MatchStatus.MATCHED]

    @property
    def low_confidence(self) -> list[MatchResult]:
        return [r for r in self.results if r.status == MatchStatus.LOW_CONFIDENCE]

    @property
    def misses(self) -> list[MatchResult]:
        return [r for r in self.results if r.status in (MatchStatus.NOT_FOUND, MatchStatus.ERROR)]

    @property
    def duration_seconds(self) -> float:
        return (self.finished_at - self.started_at).total_seconds()
