"""Pretty-print a RunReport to stdout using Rich tables."""

from __future__ import annotations

from dataclasses import dataclass

from rich.console import Console
from rich.table import Table

from spotify_hunter.models import RunReport


@dataclass(slots=True)
class ConsoleNotifier:
    name: str = "console"
    console: Console | None = None

    async def send(self, report: RunReport) -> None:
        console = self.console or Console()

        summary = Table(title=f"Spotify Hunter — {report.playlist_name}", expand=True)
        summary.add_column("Metric", style="bold")
        summary.add_column("Value", justify="right")
        summary.add_row("Source", report.source_label)
        summary.add_row("Total", str(report.total))
        summary.add_row("Matched", str(len(report.matched)))
        summary.add_row("Low confidence", str(len(report.low_confidence)))
        summary.add_row("Missed", str(len(report.misses)))
        summary.add_row("Added to playlist", str(len(report.added_uris)))
        summary.add_row("Already present", str(len(report.already_present_uris)))
        summary.add_row("Duration (s)", f"{report.duration_seconds:.1f}")
        summary.add_row("Dry run", "yes" if report.dry_run else "no")
        if report.playlist_url:
            summary.add_row("Playlist", report.playlist_url)
        console.print(summary)

        if report.low_confidence or report.misses:
            problems = Table(title="Review", expand=True)
            problems.add_column("Status", style="yellow")
            problems.add_column("Input")
            problems.add_column("Spotify match")
            problems.add_column("Score", justify="right")
            for r in (*report.low_confidence, *report.misses):
                spotify_label = (
                    f"{', '.join(r.spotify.artists)} — {r.spotify.name}" if r.spotify else "—"
                )
                problems.add_row(r.status.value, r.input.display, spotify_label, f"{r.score:.2f}")
            console.print(problems)
