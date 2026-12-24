"""Reject bad tool arguments before geocoding or weather requests."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import tools


@pytest.mark.parametrize("handler, options", [
    (tools.get_simulation_weather, {"start_date": "2024-01-01"}),
    (tools.export_epw_weather, {"start_date": "2023-01-01", "end_date": "2024-01-01"}),
    (tools.export_epw_weather, {"year": 2024, "output_path": "weather.txt"}),
    (tools.export_tmy_epw_weather, {"output_path": "weather.txt"}),
])
def test_invalid_input_before_network(monkeypatch, handler, options):
    def unexpected(*args, **kwargs):
        pytest.fail("unexpected network request")

    monkeypatch.setattr(tools.client, "_get", unexpected)
    with pytest.raises(ValueError):
        handler({"location": "Berlin", **options})
