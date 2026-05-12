"""Typer entrypoint: `spotify-hunter login | run | version`."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Annotated

import httpx
import typer

from spotify_hunter import __version__
from spotify_hunter.auth.flow import AuthorizationFlow
from spotify_hunter.auth.token_store import TokenStore
from spotify_hunter.config import Settings, load_settings
from spotify_hunter.exceptions import SpotifyHunterError
from spotify_hunter.logging_setup import configure_logging, get_logger
from spotify_hunter.notifiers.console import ConsoleNotifier
from spotify_hunter.notifiers.telegram import TelegramNotifier
from spotify_hunter.orchestrator import Orchestrator
from spotify_hunter.sources.factory import SourceKind, build_source
from spotify_hunter.spotify.client import SpotifyClient
from spotify_hunter.spotify.matcher import TrackMatcher

app = typer.Typer(
    name="spotify-hunter",
    help="RPA that ingests tracks and curates Spotify playlists.",
    no_args_is_help=True,
    add_completion=False,
)

log = get_logger(__name__)


@app.callback()
def _root(
    log_level: Annotated[str | None, typer.Option(help="debug|info|warning|error")] = None,
    log_format: Annotated[str | None, typer.Option(help="text|json")] = None,
) -> None:
    settings = load_settings()
    configure_logging(
        level=log_level or settings.log_level,  # type: ignore[arg-type]
        fmt=log_format or settings.log_format,  # type: ignore[arg-type]
    )


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(__version__)


@app.command()
def login() -> None:
    """Run the OAuth PKCE flow and persist tokens."""
    settings = load_settings()
    asyncio.run(_login(settings))


@app.command()
def run(  # noqa: PLR0913 — CLI flags map 1:1 to options; splitting hurts ergonomics
    source: Annotated[SourceKind, typer.Option(help="Source kind: csv | txt | web")],
    path: Annotated[Path, typer.Option(exists=True, dir_okay=False, readable=True)],
    playlist: Annotated[str, typer.Option(help="Playlist name to create or update")],
    public: Annotated[bool, typer.Option(help="Create as public playlist")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Match but don't write")] = False,
    include_low_confidence: Annotated[
        bool, typer.Option(help="Add low-confidence matches to the playlist")
    ] = False,
    report_path: Annotated[
        Path | None, typer.Option(help="Optional JSON report output path")
    ] = None,
) -> None:
    """Run the end-to-end pipeline."""
    settings = load_settings()
    try:
        asyncio.run(
            _run(
                settings=settings,
                source=source,
                path=path,
                playlist=playlist,
                public=public,
                dry_run=dry_run,
                include_low_confidence=include_low_confidence,
                report_path=report_path,
            )
        )
    except SpotifyHunterError as exc:
        log.error("run.failed", error=str(exc))
        raise typer.Exit(code=1) from exc


async def _login(settings: Settings) -> None:
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as http:
        flow = AuthorizationFlow(
            client_id=settings.spotify_client_id,
            redirect_uri=settings.spotify_redirect_uri,
            scopes=settings.scope_list,
            http_client=http,
        )
        tokens = await flow.authorize()
        store = TokenStore(path=settings.token_path)
        store.save(tokens)
        typer.echo(f"Tokens saved to {settings.token_path}")


async def _run(  # noqa: PLR0913
    *,
    settings: Settings,
    source: SourceKind,
    path: Path,
    playlist: str,
    public: bool,
    dry_run: bool,
    include_low_confidence: bool,
    report_path: Path | None,
) -> None:
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as http:
        flow = AuthorizationFlow(
            client_id=settings.spotify_client_id,
            redirect_uri=settings.spotify_redirect_uri,
            scopes=settings.scope_list,
            http_client=http,
        )
        store = TokenStore(path=settings.token_path)
        client = SpotifyClient(http_client=http, token_store=store, auth_flow=flow)
        await client.authenticate(interactive=False)

        notifiers = [ConsoleNotifier()]
        if settings.telegram_enabled:
            notifiers.append(  # type: ignore[arg-type]
                TelegramNotifier(
                    bot_token=settings.telegram_bot_token or "",
                    chat_id=settings.telegram_chat_id or "",
                    http_client=http,
                )
            )

        orchestrator = Orchestrator(
            client=client,
            matcher=TrackMatcher(threshold=settings.match_score_threshold),
            source=build_source(kind=source, path=path),
            notifiers=notifiers,
            playlist_name=playlist,
            public_playlist=public,
            dry_run=dry_run,
            include_low_confidence=include_low_confidence,
            max_concurrency=settings.max_concurrent_searches,
        )
        report = await orchestrator.run()

        if report_path is not None:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(report.model_dump(mode="json"), indent=2), encoding="utf-8"
            )
            log.info("report.written", path=str(report_path))
