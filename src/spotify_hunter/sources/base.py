"""Source protocol — async iterator of InputTracks."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from spotify_hunter.models import InputTrack


@runtime_checkable
class Source(Protocol):
    """A producer of InputTracks. Implementations may be sync or async, but always async-iterable."""

    name: str

    async def load(self) -> list[InputTrack]:
        ...
