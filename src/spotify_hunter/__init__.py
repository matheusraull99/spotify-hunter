"""Spotify Hunter — ingest tracks from heterogeneous sources and curate Spotify playlists."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("spotify-hunter")
except PackageNotFoundError:  # pragma: no cover - editable install before metadata exists
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]
