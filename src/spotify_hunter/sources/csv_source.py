"""CSV ingestion. Expected columns (case-insensitive): artist, title, [album], [isrc]."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from spotify_hunter.exceptions import SourceError
from spotify_hunter.models import InputTrack


@dataclass(slots=True)
class CsvSource:
    path: Path
    delimiter: str = ","
    name: str = "csv"

    async def load(self) -> list[InputTrack]:
        if not self.path.exists():
            raise SourceError(f"CSV not found: {self.path}")
        rows: list[InputTrack] = []
        with self.path.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh, delimiter=self.delimiter)
            if reader.fieldnames is None:
                raise SourceError(f"CSV has no header row: {self.path}")
            field_map = {name.lower().strip(): name for name in reader.fieldnames}
            if "artist" not in field_map or "title" not in field_map:
                raise SourceError(
                    f"CSV must contain 'artist' and 'title' columns; got {reader.fieldnames}"
                )
            for line_no, row in enumerate(reader, start=2):
                artist = (row.get(field_map["artist"]) or "").strip()
                title = (row.get(field_map["title"]) or "").strip()
                if not artist or not title:
                    raise SourceError(f"{self.path}:{line_no} — empty artist or title")
                rows.append(
                    InputTrack(
                        artist=artist,
                        title=title,
                        album=_optional(row, field_map.get("album")),
                        isrc=_optional(row, field_map.get("isrc")),
                        source=self.name,
                    )
                )
        return rows


def _optional(row: dict[str, str], key: str | None) -> str | None:
    if key is None:
        return None
    value = (row.get(key) or "").strip()
    return value or None
