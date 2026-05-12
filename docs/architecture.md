# Architecture

## Design goals

1. **Plug-in topology** — sources and notifiers are Protocols, not classes, so
   adding a new ingester (e.g. Last.fm, YouTube) or notifier (Slack, email) doesn't
   require changes to the orchestrator.
2. **Idempotent writes** — re-running with the same input must not duplicate tracks
   in the playlist. The client fetches existing URIs and diffs before adding.
3. **Failure isolation** — a failing notifier never aborts a run; a failing search
   for one track never aborts a batch. The `RunReport` carries enough context to
   triage from logs alone.
4. **Strict typing** — `mypy --strict` runs in CI. Pydantic models guard the API
   boundaries (config, OAuth payloads, source rows).

## Module map

```
spotify_hunter/
├── cli.py             ← Typer entrypoint. Builds Settings → wires Orchestrator.
├── orchestrator.py    ← Pipeline coordinator. Owns concurrency + retry policy.
├── config.py          ← Pydantic Settings: env → typed config.
├── logging_setup.py   ← structlog config (text|json).
├── models.py          ← InputTrack, SpotifyTrack, MatchResult, RunReport.
├── exceptions.py      ← Domain errors, flat hierarchy.
├── auth/
│   ├── pkce.py        ← RFC 7636 verifier/challenge primitives.
│   ├── flow.py        ← Authorization flow with loopback callback server.
│   └── token_store.py ← JSON token persistence + expiry helpers.
├── spotify/
│   ├── client.py      ← Async httpx client; 429/5xx/401 handling.
│   └── matcher.py     ← Normalisation + weighted fuzzy scoring.
├── sources/
│   ├── base.py
│   ├── csv_source.py
│   ├── txt_source.py
│   ├── web_source.py  ← Playwright; YAML/JSON-driven CSS selector config.
│   └── factory.py
└── notifiers/
    ├── base.py
    ├── console.py     ← Rich table output.
    └── telegram.py    ← Telegram Bot API.
```

## Sequence — `spotify-hunter run`

```mermaid
sequenceDiagram
    participant CLI
    participant Settings
    participant Source
    participant Client as SpotifyClient
    participant Matcher
    participant Orch as Orchestrator
    participant Notifier

    CLI->>Settings: load_settings()
    CLI->>Client: authenticate(interactive=False)
    Client->>Client: load tokens; refresh if expired
    CLI->>Orch: run()
    Orch->>Source: load()
    Source-->>Orch: list[InputTrack]
    loop per track (semaphore=N)
        Orch->>Client: search_track(t)
        Client-->>Orch: list[SpotifyTrack]
        Orch->>Matcher: match(t, candidates)
        Matcher-->>Orch: MatchResult
    end
    alt not dry_run
        Orch->>Client: find_or_create_playlist
        Orch->>Client: playlist_track_uris (diff)
        Orch->>Client: add_tracks (batches of 100)
    end
    Orch->>Notifier: send(RunReport)
```

## Matching strategy

- **ISRC short-circuit**: if the input row carries an ISRC and any candidate's ISRC
  matches, return `MATCHED` with score 1.0 — no fuzzy logic.
- **Otherwise**, normalise both sides:
  - Strip diacritics (NFKD → ASCII).
  - Drop parentheticals (`(Remastered 2011)`).
  - Drop `feat. …`, `featuring …`, `ft. …`, `with …`.
  - Drop trailing version tags (`- Remaster`, `- Live`, `- Mono`, …).
  - Drop punctuation, collapse whitespace, lowercase.
- Score = `0.6 * artist_token_set_ratio + 0.4 * title_token_set_ratio`, divided by 100.
- `MATCHED` if score ≥ threshold (default 0.78), else `LOW_CONFIDENCE`.

## OAuth PKCE flow

1. Generate `code_verifier` (64-byte URL-safe random) and `code_challenge` (S256).
2. Open the browser at `accounts.spotify.com/authorize?...&code_challenge=…`.
3. Spin up a single-shot `http.server` bound to the redirect URI host/port.
4. The callback path captures `code` + `state`; we verify `state` against ours.
5. Exchange `code` + `verifier` at `accounts.spotify.com/api/token` — receive
   access + refresh tokens.
6. Persist in `~/.spotify-hunter/tokens.json` (0600 on POSIX).
7. On `401`, refresh transparently with the refresh token and retry the request once.
