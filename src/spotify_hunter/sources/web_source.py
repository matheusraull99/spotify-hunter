"""Playwright-driven scraper. Configured via YAML/JSON — no hard-coded sites."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field, field_validator

from spotify_hunter.exceptions import SourceError
from spotify_hunter.logging_setup import get_logger
from spotify_hunter.models import InputTrack

log = get_logger(__name__)


class WebSourceConfig(BaseModel):
    """Declarative scraper config.

    The flow:
      1. Open `url`, wait for `row_selector` to appear.
      2. For each element matching `row_selector`, read sub-selectors for artist/title.
      3. Stop after `max_rows` (defensive cap).
    """

    name: str = Field(..., min_length=1)
    url: str = Field(..., pattern=r"^https?://")
    row_selector: str = Field(..., min_length=1)
    artist_selector: str = Field(..., min_length=1)
    title_selector: str = Field(..., min_length=1)
    wait_selector: str | None = None
    headless: bool = True
    max_rows: int = Field(default=200, ge=1, le=2000)
    user_agent: str | None = None
    timeout_ms: int = Field(default=30_000, ge=1_000)

    @field_validator("url")
    @classmethod
    def _no_localhost(cls, v: str) -> str:
        # Cheap guard — Playwright scraping localhost is suspicious in a published config.
        if "localhost" in v or "127.0.0.1" in v:
            raise ValueError("Refusing to scrape loopback hosts via WebSource")
        return v


@dataclass(slots=True)
class WebSource:
    config: WebSourceConfig

    @property
    def name(self) -> str:
        return self.config.name

    async def load(self) -> list[InputTrack]:
        try:
            from playwright.async_api import async_playwright  # local import for optional dep
        except ImportError as exc:  # pragma: no cover - exercised manually
            raise SourceError(
                "Playwright is required for WebSource. Run `pip install playwright && playwright install chromium`."
            ) from exc

        cfg = self.config
        rows: list[InputTrack] = []
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=cfg.headless)
            try:
                context = await browser.new_context(user_agent=cfg.user_agent)
                page = await context.new_page()
                page.set_default_timeout(cfg.timeout_ms)
                log.info("web_source.navigate", url=cfg.url, name=cfg.name)
                await page.goto(cfg.url, wait_until="domcontentloaded")
                await page.wait_for_selector(cfg.wait_selector or cfg.row_selector)

                handles = await page.query_selector_all(cfg.row_selector)
                log.info("web_source.rows_found", count=len(handles))
                for handle in handles[: cfg.max_rows]:
                    artist_el = await handle.query_selector(cfg.artist_selector)
                    title_el = await handle.query_selector(cfg.title_selector)
                    if artist_el is None or title_el is None:
                        continue
                    artist = (await artist_el.inner_text()).strip()
                    title = (await title_el.inner_text()).strip()
                    if not artist or not title:
                        continue
                    rows.append(InputTrack(artist=artist, title=title, source=cfg.name))
            finally:
                await browser.close()

        if not rows:
            raise SourceError(
                f"WebSource '{cfg.name}' yielded zero rows — verify selectors against {cfg.url}"
            )
        return rows
