"""Notifier protocol. Implementations must never raise — log and move on."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from spotify_hunter.models import RunReport


@runtime_checkable
class Notifier(Protocol):
    name: str

    async def send(self, report: RunReport) -> None:
        ...
