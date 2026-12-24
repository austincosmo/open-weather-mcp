"""Local standard time: EPW must not depend on the export date's DST."""
import sys

import pytest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp.timezones import (  # noqa: E402
    hourly_to_local_standard,
    standard_offset_hours,
)


def test_standard_offset_ignores_dst_both_hemispheres():
    assert standard_offset_hours("America/Los_Angeles", 2025) == -8.0
    assert standard_offset_hours("Europe/Berlin", 2025) == 1.0
    # Southern hemisphere: January is DST.
    assert standard_offset_hours("Australia/Sydney", 2025) == 10.0
    assert standard_offset_hours("Asia/Kathmandu", 2025) == 5.75
    assert standard_offset_hours("Africa/Casablanca", 2025) == 1.0


def test_missing_time_zone_database(monkeypatch):
    from open_weather_mcp import timezones

    def unavailable(name):
        raise timezones.ZoneInfoNotFoundError(name)

    monkeypatch.setattr(timezones, "ZoneInfo", unavailable)
    with pytest.raises(ValueError, match="tzdata"):
        hourly_to_local_standard({"time": [0]}, "America/Los_Angeles", 2025)
    with pytest.raises(ValueError, match="Missing IANA"):
        standard_offset_hours(None, 2025)


def test_unixtime_converts_to_local_standard_across_dst():
    # 2025-07-01T19:00Z is 12:00 PDT but 11:00 PST; EPW wants PST.
    july = datetime(2025, 7, 1, 19, tzinfo=timezone.utc).timestamp()
    january = datetime(2025, 1, 1, 20, tzinfo=timezone.utc).timestamp()
    hourly, offset = hourly_to_local_standard(
        {"time": [january, july], "temperature_2m": [5.0, 25.0]},
        "America/Los_Angeles", 2025,
    )
    assert offset == -8.0
    assert hourly["time"] == ["2025-01-01T12:00", "2025-07-01T11:00"]


def test_iso_timestamps_left_untouched():
    hourly = {"time": ["2025-01-01T01:00"]}
    converted, offset = hourly_to_local_standard(hourly, "Europe/Berlin", 2025)
    assert converted["time"] == ["2025-01-01T01:00"]
    assert offset == 1.0
