"""Exercise both geocoding entry points and the example command lines offline."""
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from open_weather_mcp import client, tools


@pytest.fixture
def searches(monkeypatch):
    calls = []

    def fake_get(url, params):
        assert url == client.GEOCODING_URL
        calls.append(params)
        if params["name"] in ("台北", "未知", "未知市"):
            return {}
        return {"results": [{"name": params["name"], "latitude": 31.22, "longitude": 121.46}]}

    monkeypatch.setattr(client, "_get", fake_get)
    return calls


@pytest.mark.parametrize("name", ["上海", " 上海市 ", "中国上海", "上海市，中国", "中國, 上海"])
def test_automatic_resolution(searches, name):
    assert client.resolve_location(name, None, None) == (31.22, 121.46, "上海")
    expected = {"name": "上海", "count": 1, "language": "zh", "format": "json"}
    if "中" in name:
        expected["countryCode"] = "CN"
    assert searches == [expected]


@pytest.mark.parametrize("name", ["台北市", "台北", "臺北"])
def test_suffix_fallback(searches, name):
    result = tools.geocode_location({"name": name, "count": 3})
    assert result["results"][0]["name"] == "台北市"
    assert [(p["name"], p["language"], p["count"]) for p in searches] == [
        ("台北", "zh", 3), ("台北市", "zh", 3)]


def test_empty_geocode_stops_after_two_attempts(searches):
    with pytest.raises(client.OpenMeteoError, match="未知"):
        client.resolve_location("未知", None, None)
    assert [p["name"] for p in searches] == ["未知", "未知市"]


def test_explicit_language_and_coordinates(searches):
    tools.geocode_location({"name": "上海市", "language": "en"})
    tools.geocode_location({"name": "Paris"})
    client.resolve_location(None, 0, 0)
    assert [(p["name"], p["language"]) for p in searches] == [("上海市", "en"), ("Paris", "en")]


@pytest.mark.parametrize("script, handler, args, expected", [
    ("export_epw", "export_epw_weather", ["上海", "2024"], "上海-2024.epw"),
    ("export_tmy", "export_tmy_epw_weather", ["深圳"], "深圳-tmy.epw"),
    ("export_epw", "export_epw_weather", ["Phoenix, AZ", "2024"], "phoenix-az-2024.epw"),
    ("export_tmy", "export_tmy_epw_weather", ["../北京，China"], "北京-china-tmy.epw"),
    ("export_epw", "export_epw_weather", ["上海", "2024", "自定.epw"], "自定.epw"),
    ("export_tmy", "export_tmy_epw_weather", ["!!!"], "weather-tmy.epw"),
])
def test_example_filename(monkeypatch, script, handler, args, expected):
    def export(request):
        assert request["location"] == args[0]
        assert request["output_path"] == expected
        return {**request, "hourly_rows": 8760, "reference_year": 2023,
                "selected_months": [], "note": ""}

    monkeypatch.setattr(tools, handler, export)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    main = runpy.run_path(str(ROOT / "examples" / f"{script}.py"))["main"]
    assert main([script, *args]) == 0
