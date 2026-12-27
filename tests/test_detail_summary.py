"""detail=summary (default) keeps agent token cost low; detail=full is raw."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import tools  # noqa: E402

COORDS = {"latitude": 37.33, "longitude": -121.89}


def _hourly(days=2):
    times, temps, precip = [], [], []
    for day in range(1, days + 1):
        for hour in range(24):
            times.append(f"2026-01-{day:02d}T{hour:02d}:00")
            temps.append(float(hour))          # 0..23 each day
            precip.append(0.5 if hour == 0 else 0.0)
    return {"time": times, "temperature_2m": temps, "precipitation": precip}


def test_forecast_summary_skips_hourly(monkeypatch):
    seen = {}

    def fake_forecast(lat, lon, **params):
        seen.update(params)
        return {"latitude": lat, "longitude": lon, "timezone": "UTC",
                "daily_units": {}, "daily": {"time": ["2026-01-01"]},
                "hourly_units": {}, "hourly": _hourly(1)}

    monkeypatch.setattr(tools.client, "forecast", fake_forecast)
    out = tools.get_forecast({**COORDS, "days": 3})
    assert out["detail"] == "summary"
    assert "hourly" not in out and "hourly" not in seen  # not even fetched
    assert out["daily"]["time"] == ["2026-01-01"]

    out = tools.get_forecast({**COORDS, "days": 3, "detail": "full"})
    assert "hourly" in out and "hourly" in seen


def test_simulation_summary_aggregates_by_day(monkeypatch):
    fake = {"latitude": 37.33, "longitude": -121.89, "timezone": "UTC",
            "elevation": 26.0, "hourly_units": {"temperature_2m": "°C"},
            "hourly": _hourly(2)}
    monkeypatch.setattr(tools.client, "archive", lambda *a, **k: fake)
    out = tools.get_simulation_weather(
        {**COORDS, "start_date": "2026-01-01", "end_date": "2026-01-02"})
    assert "hourly" not in out
    assert out["hourly_rows"] == 48
    assert [row["period"] for row in out["daily_summary"]] == ["2026-01-01", "2026-01-02"]
    day = out["daily_summary"][0]
    assert day["temperature_2m"] == {"min": 0.0, "max": 23.0, "mean": 11.5}
    assert day["precipitation"]["sum"] == 0.5
    assert out["degree_days"]["hours"] == 48
    json.dumps(out)

    full = tools.get_simulation_weather(
        {**COORDS, "start_date": "2026-01-01", "end_date": "2026-01-02",
         "detail": "full"})
    assert full["hourly"]["temperature_2m"][:3] == [0.0, 1.0, 2.0]


def test_historical_long_daily_range_summarizes_by_month(monkeypatch):
    times = [f"2025-{month:02d}-{day:02d}"
             for month in (1, 2, 3) for day in range(1, 29)]
    fake = {"latitude": 37.33, "longitude": -121.89, "timezone": "UTC",
            "daily_units": {},
            "daily": {"time": times, "temperature_2m_mean": [10.0] * len(times),
                      "precipitation_sum": [1.0] * len(times)}}
    monkeypatch.setattr(tools.client, "archive", lambda *a, **k: fake)
    out = tools.get_historical_weather(
        {**COORDS, "start_date": "2025-01-01", "end_date": "2025-03-28"})
    assert "daily" not in out
    assert [row["period"] for row in out["monthly_summary"]] == ["2025-01", "2025-02", "2025-03"]
    assert out["monthly_summary"][0]["precipitation_sum"]["sum"] == 28.0


def test_simulation_long_range_summarizes_by_month(monkeypatch):
    # 70 days of hourly data: per-day rows would still be token-heavy.
    times = [f"2026-{1 + d // 28:02d}-{1 + d % 28:02d}T{h:02d}:00"
             for d in range(70) for h in range(24)]
    fake = {"latitude": 37.33, "longitude": -121.89, "timezone": "UTC",
            "elevation": 26.0, "hourly_units": {},
            "hourly": {"time": times, "temperature_2m": [10.0] * len(times)}}
    monkeypatch.setattr(tools.client, "archive", lambda *a, **k: fake)
    out = tools.get_simulation_weather(
        {**COORDS, "start_date": "2026-01-01", "end_date": "2026-03-11"})
    assert "daily_summary" not in out
    assert [row["period"] for row in out["monthly_summary"]] == [
        "2026-01", "2026-02", "2026-03"]


def test_invalid_detail_is_rejected():
    with pytest.raises(ValueError, match="detail must be"):
        tools.get_forecast({**COORDS, "detail": "everything"})


@pytest.mark.parametrize("handler,endpoint", [
    (tools.get_historical_weather, "archive"), (tools.get_climate_projection, "climate"),
])
def test_daily_season_independent(monkeypatch, handler, endpoint):
    def fetch(lat, lon, start, end, timezone, **params):
        offset = seasonal if timezone == "auto" else {"Etc/GMT+8": -8}[timezone]
        return {"timezone": "America/Los_Angeles", "utc_offset_seconds": offset * 3600,
                "daily": {"time": [start], "temperature_2m_mean": [20 + offset]}}

    monkeypatch.setattr(tools.client, endpoint, fetch)
    args = {**COORDS, "start_date": "2024-01-01", "end_date": "2024-01-01"}
    seasonal = -7
    summer = handler(args)
    seasonal = -8
    assert summer == handler(args)
    assert summer["daily"]["temperature_2m_mean"] == [12]


def test_century_summary_and_model_precipitation(monkeypatch):
    times = [f"{year}-01-0{day}" for year in range(1950, 2051) for day in (1, 2)]
    daily = {"time": times, "precipitation_sum_A": [1, 2] * 101,
             "precipitation_sum_B": [3, 4] * 101}
    monkeypatch.setattr(tools.client, "climate", lambda *a, **kw: {"timezone": "UTC", "daily": daily})
    result = tools.get_climate_projection({**COORDS, "start_date": "1950-01-01",
                                          "end_date": "2050-12-31", "models": "A,B"})
    rows = result["annual_summary"]
    assert len(rows) == 101 and rows[-1]["period"] == "2050"
    assert rows[0]["precipitation_sum_A"]["sum"] == 3
    assert rows[0]["precipitation_sum_B"]["sum"] == 7
    assert len(json.dumps(result).encode()) < tools.MAX_RESULT_BYTES


def test_summary_budget_before_location_lookup(monkeypatch):
    monkeypatch.setattr(tools, "_loc", lambda args: pytest.fail("unexpected lookup"))
    with pytest.raises(ValueError, match="256 KiB"):
        tools.get_climate_projection({**COORDS, "start_date": "1950-01-01",
                                      "end_date": "2050-12-31", "models": "A,B,C,D,E"})


def test_summary_boundaries():
    args = {"start_date": "2015-01-01", "end_date": "2019-12-31"}
    assert tools._summary_key(args) == 7
    assert tools._summary_key({**args, "end_date": "2020-01-01"}, hourly=True) == 4
    assert tools._summary_key({"past_days": 92}, hourly=True) == 7


def test_fractional_daily_offset(monkeypatch):
    def fetch(*args, timezone, **params):
        if timezone == "auto":
            return {"timezone": "Australia/Adelaide"}
        assert timezone == "Australia/Darwin"
        return {"utc_offset_seconds": 34200}

    monkeypatch.setattr(tools.client, "archive", fetch)
    result = tools.get_historical_weather({**COORDS, "start_date": "2024-01-01",
                                           "end_date": "2024-01-01"})
    assert result["utc_offset_seconds"] == 34200
    assert result["timezone"] == "Australia/Adelaide"
