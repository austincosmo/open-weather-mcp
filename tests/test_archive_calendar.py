"""Regression checks for the archive request and actual-year EPW calendar."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import client, tools


def archive_rows(times):
    hourly = {name: [10.0] * len(times) for name in tools.SIMULATION_HOURLY}
    hourly["surface_pressure"] = [1013.0] * len(times)
    return {"timezone": "UTC", "hourly": {"time": times, **hourly}}


@pytest.mark.parametrize("year, hours, flag", [(2023, 8760, "No"), (2024, 8784, "Yes")])
def test_actual_year_calendar(monkeypatch, year, hours, flag):
    start = datetime(year, 1, 1, tzinfo=timezone.utc)

    def fake_get(url, params):
        assert url == client.ARCHIVE_URL
        assert params["models"] == "era5"
        times = [int((start + timedelta(hours=i)).timestamp()) for i in range(hours + 1)]
        return archive_rows(times)

    monkeypatch.setattr(client, "_get", fake_get)
    result = tools.export_epw_weather({"latitude": 0, "longitude": 0, "year": year})
    assert result["hourly_rows"] == hours
    assert result["header"][4].split(",")[1] == flag
    assert "ERA5" in result["header"][5]
    assert result["header"][7].endswith(",1/1,12/31")
    rows = result["epw_text"].splitlines()[8:]
    assert sum(row.startswith(f"{year},2,29,") for row in rows) == hours - 8760


@pytest.mark.parametrize("end, hours, flag", [
    ("2024-02-28", 24, "No"),  # Feb 29 midnight labels Feb 28 hour 24.
    ("2024-03-01", 72, "Yes"),
])
def test_partial_calendar(monkeypatch, end, hours, flag):
    start = datetime(2024, 2, 28, tzinfo=timezone.utc)
    stamps = [int(start.timestamp()) + i * 3600 for i in range(73)]
    monkeypatch.setattr(client, "_get", lambda *_: archive_rows(stamps))
    result = tools.export_epw_weather({
        "latitude": 0, "longitude": 0, "start_date": "2024-02-28", "end_date": end,
    })
    assert result["hourly_rows"] == hours
    assert result["header"][4].split(",")[1] == flag
    assert result["model"] == "era5"
    assert "GeoNames" not in result["attribution"]
    assert "ERA5" in result["attribution"] and "Copernicus" in result["attribution"]


@pytest.mark.parametrize("handler, options", [
    (tools.get_historical_weather, {}),
    (tools.get_historical_weather, {"granularity": "hourly", "detail": "full"}),
    (tools.get_simulation_weather, {}),
    (tools.export_epw_weather, {}),
])
def test_archive_boundary_and_provenance(monkeypatch, handler, options):
    def fake_get(url, params):
        assert url == client.ARCHIVE_URL
        assert params["models"] == "era5"
        assert params["start_date"] == "1940-01-01"
        return archive_rows([(datetime(1940, 1, 1) + timedelta(hours=h)).isoformat()
                             for h in range(1, 25)])

    monkeypatch.setattr(client, "_get", fake_get)
    result = handler({"latitude": 0, "longitude": 0, "start_date": "1940-01-01",
                      "end_date": "1940-01-01", **options})
    assert result["model"] == "era5"
    assert "GeoNames" not in result["attribution"]
    assert "ERA5" in result["attribution"] and "Copernicus" in result["attribution"]


def test_forecast_does_not_claim_era5(monkeypatch):
    def fake_get(url, params):
        assert url == client.FORECAST_URL
        assert "models" not in params
        return {"timezone": "UTC", "utc_offset_seconds": 0,
                "hourly": {"time": [0], "temperature_2m": [10]}}

    monkeypatch.setattr(client, "_get", fake_get)
    result = tools.get_simulation_weather({"latitude": 0, "longitude": 0})
    assert "model" not in result
    assert "ERA5" not in result["attribution"]


def test_named_export_carries_credits(monkeypatch):
    monkeypatch.setattr(client, "geocode", lambda *a, **kw: {
        "results": [{"name": "London", "latitude": 51.5, "longitude": 0}]
    })
    monkeypatch.setattr(client, "_get", lambda *_: archive_rows([3600 * i for i in range(25)]))
    result = tools.export_epw_weather({
        "location": "London", "start_date": "1970-01-01", "end_date": "1970-01-01",
    })
    line = result["epw_text"].splitlines()[6]
    assert line.startswith("COMMENTS 2,") and line.count(",") == 1
    assert result["attribution"] in line
    assert all(word in line for word in ("Open-Meteo", "GeoNames", "ERA5", "Copernicus", "CC BY 4.0"))


@pytest.mark.parametrize("detail", ["summary", "full"])
def test_climate_credit(monkeypatch, detail):
    monkeypatch.setattr(client, "climate", lambda *a, **kw: {"timezone": "UTC"})
    result = tools.get_climate_projection({
        "latitude": 0, "longitude": 0, "start_date": "2040-01-01", "end_date": "2040-02-01",
        "detail": detail, "models": "MPI_ESM1_2_XR",
    })
    assert result["models"] == "MPI_ESM1_2_XR"
    assert "CMIP6" in result["attribution"] and "Open-Meteo" in result["attribution"]


def test_geocoding_credit(monkeypatch):
    monkeypatch.setattr(client, "_get", lambda *_: {
        "results": [{"name": "Paris", "latitude": 48.86, "longitude": 2.35}]
    })
    for result in (tools.geocode_location({"name": "Paris"}),
                   tools.get_current_weather({"location": "Paris"}),
                   tools.get_forecast({"location": "Paris"})):
        assert "https://www.geonames.org/" in result["attribution"]
        assert "https://open-meteo.com/" in result["attribution"]
