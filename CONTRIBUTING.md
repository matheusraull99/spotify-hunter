# Contributing

Thanks for your interest. PRs and issues are welcome.

## Dev setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
```

## Before opening a PR

```bash
ruff check . --fix
ruff format .
mypy src
pytest
```

CI runs the same commands plus a Docker build.

## Adding a Source

1. Create `src/spotify_hunter/sources/<name>_source.py` exposing a class with:
   - `name: str` attribute
   - `async def load(self) -> list[InputTrack]`
2. Register the new kind in `sources/factory.py` (or expose your own factory).
3. Add unit tests under `tests/unit/test_sources.py`.

## Adding a Notifier

Implement the `Notifier` protocol in `src/spotify_hunter/notifiers/`. Notifiers
**must not** raise — log and return on failure so a run is never aborted by a
notifier outage.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/):
`feat(scope): …`, `fix(scope): …`, `chore: …`, `docs: …`, `test: …`, `refactor: …`.

## Releases

1. Bump `version` in `pyproject.toml`.
2. Move `Unreleased` entries in `CHANGELOG.md` under a new dated section.
3. Tag: `git tag -a vX.Y.Z -m "…" && git push --tags`.
4. The `release.yml` workflow builds the dists and creates the GitHub Release.
