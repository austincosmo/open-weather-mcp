import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import tools  # noqa: E402
from open_weather_mcp.server import handle  # noqa: E402


def test_initialize_and_tools_list():
    init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "open-weather-mcp"
    listed = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in listed["result"]["tools"]]
    assert names == [
        "geocode_location", "get_current_weather", "get_forecast",
        "get_historical_weather", "get_simulation_weather", "export_epw_weather",
        "export_tmy_epw_weather", "get_climate_projection",
    ]


def test_unknown_tool_is_error():
    resp = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                   "params": {"name": "nope", "arguments": {}}})
    assert "error" in resp


def test_simulation_weather_degree_days(monkeypatch):
    fake = {
        "latitude": 37.33, "longitude": -121.89, "timezone": "America/Los_Angeles",
        "elevation": 26.0, "hourly_units": {"temperature_2m": "°C"},
        "hourly": {"time": [f"2026-01-01T{h:02d}:00" for h in range(24)], "temperature_2m": [8.0] * 24},
    }
    monkeypatch.setattr(tools.client, "archive", lambda *a, **k: fake)
    out = tools.get_simulation_weather({
        "latitude": 37.33, "longitude": -121.89,
        "start_date": "2026-01-01", "end_date": "2026-01-01",
    })
    # 24 h at 8 °C, heating base 18 °C -> exactly 10 heating degree-days.
    assert out["degree_days"]["heating_degree_days"] == 10.0
    assert out["degree_days"]["cooling_degree_days"] == 0.0
    json.dumps(out)  # must stay JSON-serializable for MCP transport
