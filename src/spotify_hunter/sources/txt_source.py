"""Plain-text ingestion. Each non-empty line is parsed as `Artist - Title`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from spotify_hunter.exceptions import SourceError
from spotify_hunter.models import InputTrack

# en/em dashes intentionally included — common in real-world chart sources.
_SEPARATORS = (" - ", " – ", " — ", " | ", "\t")  # noqa: RUF001


@dataclass(slots=True)
class TxtSource:
    path: Path
    name: str = "txt"

    async def load(self) -> list[InputTrack]:
        if not self.path.exists():
            raise SourceError(f"Text file not found: {self.path}")
        rows: list[InputTrack] = []
        for line_no, raw in enumerate(self.path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            artist, title = _split(line, line_no, self.path)
            rows.append(InputTrack(artist=artist, title=title, source=self.name))
        return rows


def _split(line: str, line_no: int, path: Path) -> tuple[str, str]:
    for sep in _SEPARATORS:
        if sep in line:
            artist, _, title = line.partition(sep)
            artist, title = artist.strip(), title.strip()
            if artist and title:
                return artist, title
            break
    raise SourceError(f"{path}:{line_no} — could not parse 'Artist - Title' from: {line!r}")
