"""Weather observation integrity at the export boundary."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import tools
from open_weather_mcp.epw import build_epw


@pytest.mark.parametrize("dry, dew", [(None, 4), (12, None), (None, None)])
def test_missing_infrared_inputs(dry, dew):
    hourly = {"time": ["2024-01-01T01:00"], "temperature_2m": [dry], "dew_point_2m": [dew]}
    text = build_epw(hourly, city="Test", latitude=0, longitude=0, elevation_m=0,
                     timezone_offset=0, source="test")
    assert text.splitlines()[8].split(",")[12] == "9999"


def test_empty_archive_does_not_write(monkeypatch, tmp_path):
    monkeypatch.setattr(tools.client, "archive", lambda *a, **kw: {"hourly": {}})
    path = tmp_path / "weather.epw"
    with pytest.raises(ValueError, match="hour"):
        tools.export_epw_weather({"latitude": 0, "longitude": 0, "year": 2023,
                                  "output_path": str(path)})
    assert not path.exists()
