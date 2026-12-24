"""Hourly archive intervals and circular statistics."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import tools


@pytest.mark.parametrize("handler", [tools.get_historical_weather, tools.get_simulation_weather])
def test_archive_time_metadata(monkeypatch, handler):
    start = int(datetime(2025, 7, 1, 8, tzinfo=timezone.utc).timestamp())
    data = {
        "timezone": "America/Los_Angeles", "utc_offset_seconds": -25200,
        "hourly_units": {"time": "unixtime", "temperature_2m": "°C"},
        "hourly": {"time": [start + h * 3600 for h in range(-1, 26)],
                   "temperature_2m": list(range(-1, 26))},
    }
    monkeypatch.setattr(tools.client, "archive", lambda *a, **kw: data)
    result = handler({"latitude": 37, "longitude": -122, "granularity": "hourly",
                      "start_date": "2025-07-01", "end_date": "2025-07-01", "detail": "full"})
    assert result["hourly_units"]["time"] == "iso8601"
    assert result["utc_offset_seconds"] == -28800
    assert result["hourly"]["temperature_2m"] == list(range(24))
    assert result["hourly"]["time"][0] == "2025-07-01T00:00"
    assert result["hourly"]["time"][-1] == "2025-07-01T23:00"


def test_wind_wraparound():
    row, = tools._aggregate({"time": ["2025-01-01T01:00", "2025-01-01T02:00"],
                             "wind_direction_10m": [359, 1]}, 10)
    assert row["wind_direction_10m"]["mean"] == 0
