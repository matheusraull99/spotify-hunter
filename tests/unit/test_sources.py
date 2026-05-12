from __future__ import annotations

from pathlib import Path

import pytest

from spotify_hunter.exceptions import SourceError
from spotify_hunter.sources.csv_source import CsvSource
from spotify_hunter.sources.txt_source import TxtSource


async def test_csv_loads_minimum_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "tracks.csv"
    csv_path.write_text(
        "artist,title\nCaetano Veloso,Sozinho\nLos Hermanos,Anna Júlia\n",
        encoding="utf-8",
    )
    rows = await CsvSource(path=csv_path).load()
    assert [(r.artist, r.title) for r in rows] == [
        ("Caetano Veloso", "Sozinho"),
        ("Los Hermanos", "Anna Júlia"),
    ]


async def test_csv_supports_optional_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "tracks.csv"
    csv_path.write_text("Artist,Title,Album,ISRC\nA,B,C,USRC17600001\n", encoding="utf-8")
    rows = await CsvSource(path=csv_path).load()
    assert rows[0].album == "C"
    assert rows[0].isrc == "USRC17600001"


async def test_csv_missing_required_column(tmp_path: Path) -> None:
    csv_path = tmp_path / "tracks.csv"
    csv_path.write_text("artist,album\nA,B\n", encoding="utf-8")
    with pytest.raises(SourceError, match="must contain 'artist' and 'title'"):
        await CsvSource(path=csv_path).load()


async def test_csv_empty_field_raises(tmp_path: Path) -> None:
    csv_path = tmp_path / "tracks.csv"
    csv_path.write_text("artist,title\nA,\n", encoding="utf-8")
    with pytest.raises(SourceError, match="empty artist or title"):
        await CsvSource(path=csv_path).load()


async def test_csv_missing_file() -> None:
    with pytest.raises(SourceError, match="CSV not found"):
        await CsvSource(path=Path("/no/such/file.csv")).load()


async def test_txt_parses_various_separators(tmp_path: Path) -> None:
    txt = tmp_path / "tracks.txt"
    txt.write_text(
        "\n".join(
            [
                "# a comment",
                "",
                "Caetano Veloso - Sozinho",
                "Los Hermanos – Anna Júlia",  # noqa: RUF001 — en-dash on purpose
                "Tim Maia — Azul da Cor do Mar",
                "Djavan | Oceano",
                "Marisa Monte\tBeija Eu",
            ]
        ),
        encoding="utf-8",
    )
    rows = await TxtSource(path=txt).load()
    assert len(rows) == 5
    assert rows[0].artist == "Caetano Veloso"
    assert rows[-1].title == "Beija Eu"


async def test_txt_malformed_line_raises(tmp_path: Path) -> None:
    txt = tmp_path / "tracks.txt"
    txt.write_text("just a single field\n", encoding="utf-8")
    with pytest.raises(SourceError, match="could not parse"):
        await TxtSource(path=txt).load()
