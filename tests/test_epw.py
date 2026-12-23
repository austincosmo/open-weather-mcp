import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp.epw import build_epw  # noqa: E402


def test_epw_structure():
    hourly = {
        "time": [f"2025-01-01T{h:02d}:00" for h in range(24)],
        "temperature_2m": [10.0] * 24,
        "dew_point_2m": [5.0] * 24,
        "relative_humidity_2m": [70] * 24,
        "surface_pressure": [1013.0] * 24,
        "shortwave_radiation": [0] * 24,
        "direct_normal_irradiance": [0] * 24,
        "diffuse_radiation": [0] * 24,
        "terrestrial_radiation": [300] * 24,
        "wind_direction_10m": [180] * 24,
        "wind_speed_10m": [3.0] * 24,
        "cloud_cover": [50] * 24,
        "precipitation": [0.0] * 24,
    }
    epw = build_epw(hourly, city="San Jose", latitude=37.33, longitude=-121.89,
                    elevation_m=26, timezone_offset=-8, source="test")
    lines = epw.splitlines()
    assert lines[0].startswith("LOCATION,San Jose")
    assert lines[7].startswith("DATA PERIODS,1,1,Data,Wednesday,1/1,1/1")
    assert len(lines) == 8 + 24
    first = lines[8].split(",")
    assert len(first) == 35
    assert first[:5] == ["2025", "1", "1", "1", "0"]  # EPW hour = end of interval
    assert first[6] == "10.0" and first[9] == "101300"  # dry-bulb °C, pressure Pa
    last = lines[-1].split(",")
    assert last[3] == "24"  # final hour labelled 24, same day


def test_epw_location_header_and_wind_units():
    # Regression (external review 2026-12-22): LOCATION header was missing
    # the WMO field (columns shifted) and wind km/h was written as m/s.
    hourly = {
        "time": ["2025-06-01T00:00"],
        "temperature_2m": [20.0], "dew_point_2m": [10.0],
        "relative_humidity_2m": [50], "surface_pressure": [1013.0],
        "shortwave_radiation": [0], "direct_normal_irradiance": [0],
        "diffuse_radiation": [0], "wind_direction_10m": [180],
        "wind_speed_10m": [23.1],  # km/h from Open-Meteo
        "cloud_cover": [0], "precipitation": [0.0],
    }
    epw = build_epw(hourly, city="Berlin", latitude=52.52, longitude=13.41,
                    elevation_m=34, timezone_offset=1, source="test")
    header = epw.splitlines()[0].split(",")
    assert header == ["LOCATION", "Berlin", "", "", "Open-Meteo", "999999",
                      "52.52", "13.41", "1.0", "34.0"]
    row = epw.splitlines()[8].split(",")
    assert row[21] == "6.4"  # 23.1 km/h = 6.42 m/s
