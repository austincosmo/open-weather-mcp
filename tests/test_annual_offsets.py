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
