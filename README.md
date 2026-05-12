# Spotify Hunter

[![CI](https://github.com/matheus-raul/spotify-hunter/actions/workflows/ci.yml/badge.svg)](https://github.com/matheus-raul/spotify-hunter/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000)](https://github.com/astral-sh/ruff)
[![Type-checked: mypy](https://img.shields.io/badge/types-mypy-blue)](https://mypy-lang.org/)

> An RPA that ingests tracks from **heterogeneous sources** — CSV, plain text, or any
> public webpage scraped with Playwright — resolves them against the **Spotify Web
> API**, and keeps a curated playlist in sync. Pluggable sources, pluggable notifiers,
> idempotent writes, structured logs.

---

## Why this project?

Music discovery often lives outside Spotify — Billboard charts, subreddit threads,
festival lineups, a friend's text file. Spotify Hunter closes that loop:

```
 Source (CSV / TXT / Web)  ──►  Matcher (fuzzy + ISRC)  ──►  Spotify playlist
                                                       └──►  Telegram report
```

Every component is swappable through a small Protocol-based plugin surface.

## Features

- 🎯 **Smart matching** — ISRC short-circuit, then weighted fuzzy score on normalised
  artist + title (strips `(Remastered)`, `feat. X`, accents, punctuation).
- 🔐 **OAuth 2.0 PKCE** — no client secret, no proxy; tokens persisted with restrictive
  perms and refreshed transparently on 401.
- 🌐 **Pluggable sources** — `CsvSource`, `TxtSource`, declarative `WebSource`
  (Playwright + CSS selectors via YAML/JSON config).
- 📨 **Pluggable notifiers** — Rich console table and Telegram out of the box;
  add yours by implementing the `Notifier` protocol.
- ♻️ **Idempotent** — diffs against the playlist before adding; never duplicates.
- 🚦 **Resilient** — bounded exponential backoff on `429`/`5xx`, respects `Retry-After`.
- 🪵 **Structured logging** — `structlog` with text or JSON renderer, correlation-ready.
- 🐳 **Containerised** — multi-stage Dockerfile with Chromium already installed.
- ✅ **CI** — Ruff + mypy `--strict` + pytest matrix + Docker build, all on every PR.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        CSV[CsvSource]
        TXT[TxtSource]
        WEB[WebSource\nPlaywright]
    end

    subgraph Core
        ORCH[Orchestrator]
        MATCH[TrackMatcher]
        AUTH[AuthorizationFlow\nPKCE]
        CLIENT[SpotifyClient\nasync httpx]
    end

    subgraph Notifiers
        CON[ConsoleNotifier]
        TG[TelegramNotifier]
    end

    CSV & TXT & WEB --> ORCH
    AUTH --> CLIENT
    ORCH --> CLIENT
    ORCH --> MATCH
    MATCH --> ORCH
    ORCH --> CON
    ORCH --> TG
```

## Quick start

### 1. Create a Spotify app
Go to <https://developer.spotify.com/dashboard>, create an app, and add
`http://127.0.0.1:8765/callback` to the **Redirect URIs** list. Copy the **Client ID**.

### 2. Install
```bash
git clone https://github.com/matheus-raul/spotify-hunter.git
cd spotify-hunter
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
playwright install chromium    # only if you'll use WebSource
cp .env.example .env           # then edit and set SPOTIFY_CLIENT_ID
```

### 3. Authorise
```bash
spotify-hunter login
```
A browser tab opens, you approve, the loopback server captures the code, tokens are
saved to `~/.spotify-hunter/tokens.json`.

### 4. Run
```bash
# From a CSV
spotify-hunter run --source csv --path examples/tracks.csv --playlist "Hunter — Sample"

# From plain text
spotify-hunter run --source txt --path examples/tracks.txt --playlist "Hunter — Sample"

# Scraped from the web
spotify-hunter run --source web --path examples/web_source.yaml --playlist "Hunter — Web"

# Match but don't write
spotify-hunter run --source csv --path examples/tracks.csv --playlist "X" --dry-run

# Persist a JSON report
spotify-hunter run --source csv --path examples/tracks.csv --playlist "X" \
                   --report-path reports/last.json
```

## Source configs

### CSV
Required columns (case-insensitive): `artist`, `title`. Optional: `album`, `isrc`.

```csv
artist,title,isrc
Caetano Veloso,Sozinho,BRRGE9700001
Los Hermanos,Anna Júlia,
```

### TXT
One track per line. Accepted separators: `-`, `–`, `—`, `|`, tab.
Lines beginning with `#` are comments.

```text
# my Sunday picks
Caetano Veloso - Sozinho
Tim Maia — Azul da Cor do Mar
Djavan | Oceano
```

### Web (Playwright)
```yaml
# examples/web_source.yaml
name: my-blog-top-50
url: https://example.com/charts
row_selector: "ol.chart > li"
artist_selector: ".artist"
title_selector: ".song"
wait_selector: "ol.chart"   # optional — defaults to row_selector
max_rows: 100
headless: true
```

> ⚠️ Only scrape pages you have permission to access, and respect each site's terms
> of service and `robots.txt`. `WebSource` refuses loopback URLs to avoid accidents.

## Docker

```bash
docker compose --profile app up --build
# or, image only:
docker build -t spotify-hunter .
docker run --rm --network=host --env-file .env spotify-hunter run --help
```

`--network=host` is needed during `login` so the OAuth redirect to `127.0.0.1:8765`
reaches the host browser.

## Development

```bash
pip install -e ".[dev]"
pre-commit install

ruff check . && ruff format --check .
mypy src
pytest
```

The default `pytest` invocation produces a coverage report:
```
---------- coverage: platform … --------
spotify_hunter/...                   ~ 85%+
```

## Project layout

```
src/spotify_hunter/
  auth/          OAuth PKCE flow + file-backed token store
  spotify/       async API client + fuzzy matcher
  sources/       CsvSource, TxtSource, WebSource (Playwright)
  notifiers/     ConsoleNotifier (Rich), TelegramNotifier
  orchestrator.py  end-to-end pipeline
  cli.py         Typer entrypoint: login / run / version
tests/
  unit/          pkce, matcher, sources, token store, client, orchestrator
```

## Roadmap

- Last.fm scrobble source
- YouTube playlist source
- Redis-backed search cache (config wiring present, glue in `_search`)
- Diff mode: replace playlist contents instead of append
- Discord notifier

## License

[MIT](LICENSE) © Matheus Raul
