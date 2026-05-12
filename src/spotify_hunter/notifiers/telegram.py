"""Telegram Bot API notifier. Failures are logged, not raised."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from spotify_hunter.logging_setup import get_logger
from spotify_hunter.models import RunReport

log = get_logger(__name__)


@dataclass(slots=True)
class TelegramNotifier:
    bot_token: str
    chat_id: str
    http_client: httpx.AsyncClient
    name: str = "telegram"

    async def send(self, report: RunReport) -> None:
        text = self._render(report)
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            response = await self.http_client.post(
                url,
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            if response.status_code >= 400:
                log.warning(
                    "telegram.send_failed",
                    status=response.status_code,
                    body=response.text[:300],
                )
        except httpx.HTTPError as exc:
            log.warning("telegram.transport_error", error=str(exc))

    @staticmethod
    def _render(report: RunReport) -> str:
        link = (
            f'<a href="{report.playlist_url}">{report.playlist_name}</a>'
            if report.playlist_url
            else report.playlist_name
        )
        lines = [
            f"<b>Spotify Hunter</b> — {link}",
            f"Source: <code>{report.source_label}</code>",
            f"Matched: <b>{len(report.matched)}</b> / {report.total}",
            f"Low confidence: {len(report.low_confidence)}",
            f"Missed: {len(report.misses)}",
            f"Added: {len(report.added_uris)} (already present: {len(report.already_present_uris)})",
            f"Duration: {report.duration_seconds:.1f}s",
        ]
        if report.dry_run:
            lines.append("<i>dry-run (no writes performed)</i>")
        return "\n".join(lines)
