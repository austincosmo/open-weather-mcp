"""Optional cooperative cancellation and progress for a running MCP tool."""
from __future__ import annotations

from concurrent.futures import CancelledError
from contextvars import ContextVar
from threading import Event
from typing import Callable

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
