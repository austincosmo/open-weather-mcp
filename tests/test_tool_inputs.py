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


DATES = {"start_date": "2024-02-01", "end_date": "2024-02-29"}
PLACE = {"location": "Berlin"}


@pytest.mark.parametrize("name, args", [
    ("geocode_location", {}),
    ("geocode_location", {"name": "  "}),
    ("geocode_location", {"name": "Berlin", "count": 101}),
    ("get_current_weather", {"latitude": 10}),
    ("get_current_weather", {"latitude": 91, "longitude": 0}),
    ("get_current_weather", {"latitude": 0, "longitude": -181}),
    ("get_current_weather", {"latitude": float("nan"), "longitude": 0}),
    ("get_current_weather", {**PLACE, "latitude": 0, "longitude": 0}),
    ("get_current_weather", {**PLACE, "units": "si"}),
    ("get_forecast", {**PLACE, "days": True}),
    ("get_forecast", {**PLACE, "days": 17}),
    ("get_forecast", {**PLACE, "day": 3}),
    ("get_historical_weather", {**PLACE, **DATES, "start_date": "20240201"}),
    ("get_historical_weather", {**PLACE, **DATES, "end_date": "2024-02-30"}),
    ("get_historical_weather", {**PLACE, **DATES, "granularity": "minute"}),
    ("get_simulation_weather", {**PLACE, **DATES, "past_days": 0}),
    ("get_simulation_weather", {**PLACE, "past_days": 93}),
    ("get_simulation_weather", {**PLACE, "heating_base_c": float("inf")}),
    ("get_simulation_weather", {**PLACE, "end_date": "2024-01-01"}),
    ("get_climate_projection", {**PLACE, **DATES, "end_date": "2051-01-01"}),
    ("export_epw_weather", PLACE),
    ("export_epw_weather", {**PLACE, **DATES, "year": 2024}),
    ("export_epw_weather", {**PLACE, **DATES, "start_date": "2024-03-01"}),
    ("export_epw_weather", {**PLACE, **DATES, "overwrite": True}),
    ("export_epw_weather", {**PLACE, **DATES, "overwrite": "false", "output_path": "x.epw"}),
    ("export_tmy_epw_weather", {**PLACE, "start_year": 2020, "end_year": 2020}),
    ("export_tmy_epw_weather", {**PLACE, "reference_year": 2024}),
    ("export_tmy_epw_weather", {**PLACE, "reference_year": 9999}),
])
def test_reject_before_geocoding(monkeypatch, name, args):
    monkeypatch.setattr(tools.client, "_get", lambda *a: pytest.fail("network request"))
    with pytest.raises(ValueError):
        tools.HANDLERS[name](args)


def test_public_schema_exposes_bounds_and_file_policy():
    schemas = {t["name"]: t["inputSchema"] for t in tools.public_tool_list()}
    assert schemas["get_forecast"]["properties"]["days"]["maximum"] == 16
    for tool in ("export_epw_weather", "export_tmy_epw_weather"):
        assert schemas[tool]["properties"]["overwrite"]["default"] is False
        assert schemas[tool]["additionalProperties"] is False


@pytest.mark.parametrize("start, end", [
    ("2023-07-01", "2024-06-30"),
    ("2024-02-29", "2025-02-28"),
])
def test_full_calendar_year_allowed(start, end):
    tools.validate({**PLACE, "start_date": start, "end_date": end},
                   tools.SCHEMAS["export_epw_weather"])
