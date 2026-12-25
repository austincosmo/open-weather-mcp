"""Exercise MCP limits and annual reuse without calling the archive."""
import json
from itertools import count
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import client, server, tmy_cache, tools


def test_expiry_capacity_and_isolation(monkeypatch):
    now = 1000
    monkeypatch.setattr(tmy_cache, "monotonic", lambda: now)
    monkeypatch.setattr(tmy_cache, "MAX_YEARS", 2)
    cache = tmy_cache.YearCache()
    a, b, c = [(1.0, 2.0, "era5", year, 2024) for year in (2021, 2022, 2023)]
    data = ({"timezone": "UTC", "hourly": "raw"}, {"temperature_2m": [1]}, 0)
    cache.put(a, data)
    cache.put(b, data)
    site, hourly, _ = cache.get(a)
    assert "hourly" not in site
    hourly["temperature_2m"].clear()
    cache.put(c, data)
    assert cache.get(b) is None
    assert cache.get(c) and cache.get(a)[1]["temperature_2m"] == [1]
    assert cache.get((1.0, 2.0, "era5", 2021, 2023)) is None
    assert cache.get((1.0, 2.1, "era5", 2021, 2024)) is None
    now += tmy_cache.TTL_SECONDS
    assert cache.get(a) is None
    cache.put(a, ({}, {"temperature_2m": [None]}, 0))
    assert cache.get(a) is None
    monkeypatch.setattr(tmy_cache, "MAX_YEAR_BYTES", 10)
    cache.put(a, data)
    assert cache.get(a) is None


@pytest.fixture
def archive(monkeypatch, tmp_path):
    calls = []

    def fetch(lat, lon, start, end, **kwargs):
        begin = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
        count = ((datetime.fromisoformat(end).date() - begin.date()).days + 1) * 24
        calls.append((lat, lon, start))
        hourly = {key: [10] * count for key in kwargs["hourly"].split(",")}
        hourly["surface_pressure"] = [1013] * count
        hourly["time"] = [int(begin.timestamp()) + 3600 * i for i in range(count)]
        return {"timezone": "UTC", "latitude": lat, "longitude": lon, "hourly": hourly}

    monkeypatch.setenv("OPEN_WEATHER_MCP_EXPORT_DIR", str(tmp_path))
    monkeypatch.setattr(client, "archive", fetch)
    return calls


def call(session, name, *, request_id=1, **options):
    return session.handle({"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                           "params": {"name": name, "arguments": {
                               "latitude": 0, "longitude": 0, **options}}})


def test_inline_boundary_and_full_file(archive, tmp_path):
    session = server.Session()
    session.ready = True
    result = call(session, "export_epw_weather", start_date="2024-01-01", end_date="2024-01-31")
    data = json.loads(result["result"]["content"][0]["text"])
    assert data["hourly_rows"] == 744 and "epw_text" in data
    result = call(session, "export_epw_weather", year=2024, output_path="year.epw")
    data = json.loads(result["result"]["content"][0]["text"])
    assert "epw_text" not in data
    assert (tmp_path / "year.epw").stat().st_size == data["bytes"] > server.MAX_RESULT_BYTES


def test_worker_reuses_valid_years_after_failure(archive, tmp_path, monkeypatch):
    from queue import Queue

    fetch = client.archive

    def flaky(*args, **kwargs):
        data = fetch(*args, **kwargs)
        if len(archive) == 2:
            data["hourly"]["time"].pop()
        return data

    monkeypatch.setattr(client, "archive", flaky)
    replies = Queue()
    session = server.Session(replies.put)
    session.ready = True

    ids = count()

    def export(filename):
        call(session, "export_tmy_epw_weather", start_year=2022, end_year=2023,
             request_id=next(ids), output_path=filename)
        return replies.get(timeout=30)["result"]

    try:
        assert export("first.epw")["isError"]
        assert not (tmp_path / "first.epw").exists()
        assert not export("second.epw")["isError"]
        assert len(archive) == 3 and archive[1] == archive[2]
        assert not export("third.epw")["isError"]
        assert len(archive) == 3
        assert (tmp_path / "second.epw").read_bytes() == (tmp_path / "third.epw").read_bytes()
        assert export("third.epw")["isError"]
        key = (0, 0, client.ARCHIVE_MODEL, 2022, 2023)
        assert session.resources.years.get(key)
        assert server.Session().resources.years.get(key) is None
    finally:
        session.close()
    assert session.resources.years.get(key) is None


def test_mcp_schema_only_requires_tmy_path():
    listing = {t["name"]: t["inputSchema"] for t in tools.public_tool_list()}
    assert "output_path" in listing["export_tmy_epw_weather"]["required"]
    assert "output_path" not in tools.SCHEMAS["export_tmy_epw_weather"].get("required", ())
