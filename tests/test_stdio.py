"""End-to-end MCP stdio regression tests."""
import json
import subprocess
import sys
from pathlib import Path


def test_invalid_messages_do_not_end_session():
    ping = {"jsonrpc": "2.0", "id": 0, "method": "ping"}
    frames = [b"{", b"[]", b'{"jsonrpc":"2.0","id":1,"method":null}', json.dumps(ping).encode()]
    proc = subprocess.run(
        [sys.executable, "-m", "open_weather_mcp"],
        cwd=Path(__file__).resolve().parents[1] / "src",
        input=b"\n".join(frames) + b"\n", capture_output=True, timeout=10, check=True,
    )
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["error"]["code"] for r in replies[:-1]] == [-32700, -32600, -32600]
    assert replies[-1] == {"jsonrpc": "2.0", "id": 0, "result": {}}
