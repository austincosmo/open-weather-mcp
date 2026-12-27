"""Annual offsets must not depend on the sign convention for Ramadan DST."""
import sys
from datetime import timedelta, tzinfo
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import timezones


@pytest.mark.parametrize("zone", ["Africa/Casablanca", "Africa/El_Aaiun"])
@pytest.mark.parametrize("base", [0, 1], ids=["rearguard", "vanguard"])
def test_ramadan_representations(monkeypatch, zone, base):
    class RamadanZone(tzinfo):
        def utcoffset(self, dt):
            return timedelta(hours=0 if dt.month == 3 else 1)

        def dst(self, dt):
            return self.utcoffset(dt) - timedelta(hours=base)

    monkeypatch.setattr(timezones, "ZoneInfo", lambda name: RamadanZone())
    assert timezones.standard_offset_hours(zone, 2025) == 1


@pytest.mark.parametrize("zone, early, eighties", [
    ("Africa/Casablanca", 0, 1), ("Africa/El_Aaiun", -1, 0),
])
def test_historical_rules_and_transition_years(zone, early, eighties):
    for year, expected in [(1970, early), (1985, eighties), (2017, 0), (2018, 0),
                           (2019, 1), (2026, 1), (2027, 0)]:
        assert timezones.standard_offset_hours(zone, year) == expected


def test_export_records_policy(monkeypatch):
    from open_weather_mcp import tools

    times = [f"2025-03-01T{h:02d}:00" for h in range(1, 24)] + ["2025-03-02T00:00"]
    data = {"timezone": "Africa/Casablanca", "hourly": {
        "time": times, **{k: [10] * 24 for k in tools.SIMULATION_HOURLY},
    }}
    monkeypatch.setattr(tools.client, "archive", lambda *a, **kw: data)
    result = tools.export_epw_weather({"latitude": 33, "longitude": -7,
                                       "start_date": "2025-03-01", "end_date": "2025-03-01"})
    assert result["offset_policy"] == "morocco_annual_2026c"
    assert result["utc_offset_seconds"] == 3600 and result["offset_year"] == 2025
    assert result["timezone"] == "Africa/Casablanca"
    assert result["offset_policy"] in result["header"][5]


@pytest.mark.parametrize("base", [0, 1])
def test_dublin_winter_offset(monkeypatch, base):
    assert timezones.standard_offset_hours("Europe/Dublin", 2025) == 0

    class Dublin(tzinfo):
        def utcoffset(self, dt):
            return timedelta(hours=int(4 <= dt.month <= 10))

        def dst(self, dt):
            return self.utcoffset(dt) - timedelta(hours=base)

    monkeypatch.setattr(timezones, "ZoneInfo", lambda name: Dublin())
    assert timezones.standard_offset_hours("Europe/Dublin", 2025) == 0
