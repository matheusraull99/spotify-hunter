"""Map CLI flags to a concrete Source instance."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from spotify_hunter.exceptions import SourceError
from spotify_hunter.sources.base import Source
from spotify_hunter.sources.csv_source import CsvSource
from spotify_hunter.sources.txt_source import TxtSource
from spotify_hunter.sources.web_source import WebSource, WebSourceConfig

SourceKind = Literal["csv", "txt", "web"]


def build_source(*, kind: SourceKind, path: Path) -> Source:
    if kind == "csv":
        return CsvSource(path=path)
    if kind == "txt":
        return TxtSource(path=path)
    if kind == "web":
        return _build_web_source(path)
    raise SourceError(f"Unknown source kind: {kind!r}")


def _build_web_source(path: Path) -> WebSource:
    if not path.exists():
        raise SourceError(f"Web source config not found: {path}")
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore[import-not-found]
        except ImportError as exc:
            raise SourceError(
                "PyYAML not installed. Either use a .json config or `pip install pyyaml`."
            ) from exc
        data = yaml.safe_load(raw)
    else:
        data = json.loads(raw)
    return WebSource(config=WebSourceConfig.model_validate(data))
