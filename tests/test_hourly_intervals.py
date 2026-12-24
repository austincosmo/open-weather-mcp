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
    extra = {"granularity": "hourly"} if handler == tools.get_historical_weather else {}
    result = handler({"latitude": 37, "longitude": -122, **extra,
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


@pytest.mark.parametrize("handler", [tools.get_historical_weather, tools.get_simulation_weather])
@pytest.mark.parametrize("days", [1, 63])
def test_precipitation_and_solar_follow_interval_across_month(monkeypatch, handler, days):
    start = int(datetime(2025, 1, 31, tzinfo=timezone.utc).timestamp())
    n = days * 24
    # The two midnight values close Jan 30 (outside the request) and Jan 31.
    pulse = [0] * (n + 1)
    pulse[0], pulse[24] = 9, 4
    data = {"timezone": "UTC", "hourly": {
        "time": [start + h * 3600 for h in range(n + 1)],
        "temperature_2m": pulse, "precipitation": pulse, "shortwave_radiation": pulse,
    }}

    def archive(lat, lon, first, last, **params):
        assert first < "2025-01-31" and last > args["end_date"]
        assert params["timeformat"] == "unixtime"
        return data

    monkeypatch.setattr(tools.client, "archive", archive)
    extra = {"granularity": "hourly"} if handler == tools.get_historical_weather else {}
    args = {"latitude": 0, "longitude": 0, **extra,
            "start_date": "2025-01-31", "end_date": "2025-01-31" if days == 1 else "2025-04-03"}
    result = handler(args)
    assert result["hourly_units"]["time"] == "iso8601"
    assert result["time_basis"].endswith("hour start")
    assert result["utc_offset_seconds"] == 0
    assert result["hourly_rows"] == n
    rows = result["daily_summary" if days == 1 else "monthly_summary"]
    assert rows[0]["period"] == ("2025-01-31" if days == 1 else "2025-01")
    assert rows[0]["temperature_2m"]["max"] == 9
    assert rows[0]["precipitation"]["sum"] == 4
    assert rows[0]["shortwave_radiation"]["max"] == 4
    if days > 1:
        assert rows[1]["precipitation"]["sum"] == 0
        assert rows[1]["temperature_2m"]["max"] == 4


def test_gap_never_shifts_following_readings(monkeypatch):
    data = {"timezone": "Asia/Kathmandu", "hourly": {
        "time": ["2025-01-01T00:00", "2025-01-01T02:00"],
        "temperature_2m": [10, 12], "precipitation": [5, 7],
    }}
    monkeypatch.setattr(tools.client, "archive", lambda *a, **kw: data)
    result = tools.get_simulation_weather({"latitude": 27, "longitude": 85, "detail": "full",
                                           "start_date": "2025-01-01", "end_date": "2025-01-01"})
    assert result["utc_offset_seconds"] == 20700
    assert result["hourly"]["temperature_2m"][:3] == [10, None, 12]
    assert result["hourly"]["precipitation"][:3] == [None, 7, None]
    assert result["temperature_coverage"]["valid_hours"] == 2


def test_opposing_directions_have_no_mean():
    row, = tools._aggregate({"time": ["2025-01-01T01:00", "2025-01-01T02:00"],
                             "wind_direction_10m": [90, 270]}, 10)
    assert row["wind_direction_10m"]["mean"] is None


def test_partial_totals_mark_missing_values():
    row, = tools._aggregate({"time": ["2025-01-01T01:00", "2025-01-01T02:00"],
                             "precipitation": [2, None], "cloud_cover": [None, None]}, 10)
    assert row["precipitation"]["missing"] == 1
    assert row["precipitation"]["sum"] == 2
    assert row["cloud_cover"] == {"missing": 2}


@pytest.mark.parametrize("bad", ["2025-01-01T00:00", "2025-01-01T01:30"])
def test_bad_hour_cannot_overwrite_another_slot(monkeypatch, bad):
    data = {"timezone": "UTC", "hourly": {"time": ["2025-01-01T00:00", bad], "temperature_2m": [10, 20]}}
    monkeypatch.setattr(tools.client, "archive", lambda *a, **kw: data)
    with pytest.raises(ValueError, match="timestamp"):
        tools._archive_hours(0, 0, "2025-01-01", "2025-01-01")


def test_simulation_forecast_summer_midnight(monkeypatch):
    start = int(datetime(2025, 7, 1, 7, tzinfo=timezone.utc).timestamp())

    def forecast(lat, lon, **params):
        assert params["forecast_days"] == 2
        assert params["timeformat"] == "unixtime"
        return {"timezone": "America/Los_Angeles", "utc_offset_seconds": -25200,
                "hourly": {"time": [start + h * 3600 for h in range(48)],
                           "temperature_2m": list(range(48)),
                           "precipitation": [0] * 25 + [5] + [0] * 22}}

    monkeypatch.setattr(tools.client, "forecast", forecast)
    result = tools.get_simulation_weather({"latitude": 37, "longitude": -122, "days": 1})
    assert result["utc_offset_seconds"] == -28800
    row, = result["daily_summary"]
    assert row["period"] == "2025-07-01"
    assert row["temperature_2m"]["min"] == 1
    assert row["precipitation"]["sum"] == 5


def test_recent_archive_padding_stops_today(monkeypatch):
    from datetime import timedelta

    today = datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)

    def archive(lat, lon, start, end, **kwargs):
        assert end == today.isoformat()
        return {"timezone": "UTC", "hourly": {"time": [yesterday.isoformat() + "T00:00"],
                                              "temperature_2m": [10]}}

    monkeypatch.setattr(tools.client, "archive", archive)
    tools._archive_hours(0, 0, yesterday.isoformat(), yesterday.isoformat())
