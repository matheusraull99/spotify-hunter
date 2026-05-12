"""Source protocol — produces InputTracks."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from spotify_hunter.models import InputTrack


@runtime_checkable
class Source(Protocol):
    """A producer of InputTracks. Implementations may store `name` as a plain attribute or property."""

    @property
    def name(self) -> str: ...

    async def load(self) -> list[InputTrack]: ...
