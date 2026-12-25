"""Bounded, in-memory reuse of complete local-standard years in one MCP session."""
from __future__ import annotations

import json
from collections import OrderedDict
from time import monotonic
from typing import Any

# Coordinates, archive model, source year and offset-policy year. A different
# final year can change the site's standard offset across the entire record.
Key = tuple[float, float, str, int, int]
Year = tuple[dict[str, Any], dict[str, list], float]
MAX_YEARS = 30
MAX_YEAR_BYTES = 1024 * 1024
TTL_SECONDS = 3600


class YearCache:
    """Single-worker LRU. JSON snapshots avoid sharing mutable archive lists."""

    def __init__(self) -> None:
        self._entries: OrderedDict[Key, tuple[float, bytes]] = OrderedDict()

    def clear(self) -> None:
        self._entries.clear()

    def get(self, key: Key) -> Year | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires, payload = entry
        if monotonic() >= expires:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        site, hourly, offset = json.loads(payload)
        return site, hourly, offset

    def put(self, key: Key, year: Year) -> None:
        data, hourly, offset = year
        if any(None in series for series in hourly.values()):
            return
        # Drop the padded raw archive response, including its duplicate hourly data.
        site = {k: data.get(k) for k in ("latitude", "longitude", "timezone", "elevation")}
        payload = json.dumps((site, hourly, offset), separators=(",", ":")).encode()
        if len(payload) > MAX_YEAR_BYTES:
            return
        self._entries[key] = (monotonic() + TTL_SECONDS, payload)
        self._entries.move_to_end(key)
        if len(self._entries) > MAX_YEARS:
            self._entries.popitem(last=False)
