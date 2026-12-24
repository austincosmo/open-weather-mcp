"""Regression checks for the archive request and actual-year EPW calendar."""
from datetime import datetime, timedelta, timezone

import pytest

from open_weather_mcp import client, tools


@pytest.mark.parametrize("year, hours, flag", [(2023, 8760, "No"), (2024, 8784, "Yes")])
def test_actual_year_calendar(monkeypatch, year, hours, flag):
    start = datetime(year, 1, 1, tzinfo=timezone.utc)

    def fake_get(url, params):
        assert url == client.ARCHIVE_URL
        assert params["models"] == "era5"
        times = [int((start + timedelta(hours=i)).timestamp()) for i in range(hours + 1)]
        return {"timezone": "UTC", "hourly": {"time": times}}

    monkeypatch.setattr(client, "_get", fake_get)
    result = tools.export_epw_weather({"latitude": 0, "longitude": 0, "year": year})
    assert result["hourly_rows"] == hours
    assert result["header"][4].split(",")[1] == flag
    assert "ERA5" in result["header"][5]
    assert result["header"][7].endswith(",1/1,12/31")
    rows = result["epw_text"].splitlines()[8:]
    assert sum(row.startswith(f"{year},2,29,") for row in rows) == hours - 8760
