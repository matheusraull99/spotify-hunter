# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] — 2026-05-12

### Added
- OAuth 2.0 PKCE authorization flow with loopback callback server.
- File-backed token store with automatic refresh on expiry / `401`.
- Async Spotify Web API client with bounded retries on `429` / `5xx`.
- Track matcher: ISRC short-circuit + weighted fuzzy score on normalised text.
- Sources: `CsvSource`, `TxtSource`, declarative Playwright-driven `WebSource`.
- Notifiers: `ConsoleNotifier` (Rich), `TelegramNotifier`.
- Orchestrator: idempotent playlist sync, dry-run mode, JSON report output.
- Typer CLI: `login`, `run`, `version`.
- Dockerfile (multi-stage), docker-compose with Redis.
- GitHub Actions: lint (Ruff), type-check (mypy strict), test matrix, Docker build.
- Dependabot config, pre-commit config, issue/PR templates.

[Unreleased]: https://github.com/matheus-raul/spotify-hunter/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/matheus-raul/spotify-hunter/releases/tag/v0.1.0
