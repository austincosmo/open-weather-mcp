"""Check the public version surfaces even when running from a source tree."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import __version__, client, server


def test_version_matches_changelog_and_clients():
    changelog = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
    assert f"## {__version__} " in changelog.read_text(encoding="utf-8")
    assert client.USER_AGENT.split()[0] == f"open-weather-mcp/{__version__}"
    response = server.Session().handle({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": server.PROTOCOL_VERSION, "capabilities": {},
                   "clientInfo": {"name": "version-check", "version": "1"}},
    })
    assert response["result"]["serverInfo"]["version"] == __version__
