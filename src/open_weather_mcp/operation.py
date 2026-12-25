"""Optional cooperative cancellation and progress for a running MCP tool."""
from __future__ import annotations

from concurrent.futures import CancelledError
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Event
from typing import Callable

from .tmy_cache import YearCache


@dataclass
class SessionResources:
    years: YearCache = field(default_factory=YearCache)


# Direct Python calls have no MCP output budget or shared cache.
session: ContextVar[SessionResources | None] = ContextVar("session", default=None)
cancelled: ContextVar[Event | None] = ContextVar("cancelled", default=None)
progress: ContextVar[Callable[[int, int], None] | None] = ContextVar("progress", default=None)


def checkpoint() -> None:
    event = cancelled.get()
    if event is not None and event.is_set():
        raise CancelledError()


def report(done: int, total: int) -> None:
    checkpoint()
    callback = progress.get()
    if callback is not None:
        callback(done, total)
