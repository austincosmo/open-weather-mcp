"""Infrared cloud correction and honest TMY methodology claims."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import tools
from open_weather_mcp.epw import build_epw, horizontal_infrared
from open_weather_mcp.tmy import INDEX_WEIGHTS

ROOT = Path(__file__).resolve().parents[1]


def test_clear_sky_matches_energyplus_example():
    # EnergyPlus EPW dictionary example: dry 20 C, dew 10 C, N=0 -> ~341 W/m2.
    assert horizontal_infrared(20, 10, 0) == pytest.approx(341, abs=2)


def test_cloud_cover_increases_infrared_by_clark_allen_factor():
    clear = horizontal_infrared(20, 10, 0)
    overcast = horizontal_infrared(20, 10, 100)
    # N=10: 1 + 0.224 - 0.35 + 0.28 = 1.154, below the emissivity cap here.
    assert overcast == pytest.approx(clear * 1.154, rel=1e-9)
    assert horizontal_infrared(20, 10, 50) > clear


def test_emissivity_is_capped_at_one():
    # Hot, saturated, overcast: uncapped emissivity would exceed 1.
    value = horizontal_infrared(35, 35, 100)
    blackbody = 5.6697e-8 * (35 + 273.15) ** 4
    assert value == pytest.approx(blackbody)


@pytest.mark.parametrize("dry,dew,cloud", [
    (20, 10, None), (20, None, 50), (None, 10, 50),
    (20, 10, float("nan")), (20, 10, 101), (20, 10, -1),
])
def test_missing_or_invalid_inputs_have_no_estimate(dry, dew, cloud):
    dry = math.nan if dry is None else dry
    dew = math.nan if dew is None else dew
    cloud = math.nan if cloud is None else cloud
    assert horizontal_infrared(dry, dew, cloud) is None


def test_missing_cloud_cover_writes_missing_code_not_clear_sky():
    hourly = {"time": ["2024-01-01T01:00"], "temperature_2m": [20],
              "dew_point_2m": [10]}
    text = build_epw(hourly, city="Test", latitude=0, longitude=0,
                     elevation_m=0, timezone_offset=0, source="test")
    row = text.splitlines()[8].split(",")
    assert row[12] == "9999"  # horizontal infrared
    assert row[22] == row[23] == "99"  # total / opaque sky cover


def test_cloudy_row_uses_correction_and_tenths():
    hourly = {"time": ["2024-01-01T01:00"], "temperature_2m": [20],
              "dew_point_2m": [10], "cloud_cover": [100]}
    text = build_epw(hourly, city="Test", latitude=0, longitude=0,
                     elevation_m=0, timezone_offset=0, source="test")
    row = text.splitlines()[8].split(",")
    assert int(row[12]) == round(horizontal_infrared(20, 10, 100))
    assert row[22] == row[23] == "10"


def test_tmy_weights_are_original_sandia_not_tmy3():
    assert sum(INDEX_WEIGHTS.values()) == 24
    assert INDEX_WEIGHTS[("shortwave_radiation", "total")] == 12
    # TMY3 would add a direct-normal index at 5/20; this ranking has none.
    assert not any("direct" in variable for variable, _ in INDEX_WEIGHTS)


def test_public_wording_does_not_claim_tmy3():
    description = next(
        tool["description"] for tool in tools.TOOLS
        if tool["name"] == "export_tmy_epw_weather"
    )
    assert "not TMY3" in description
    for name in ("README.md", "README.zh-CN.md", "examples/export_tmy.py"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "the TMY3 method" not in text
        assert "即 TMY3 方法" not in text
        assert "TMY3" in text  # the distinction is stated, not hidden
