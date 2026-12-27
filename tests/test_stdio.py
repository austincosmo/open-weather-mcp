"""End-to-end MCP stdio regression tests."""
import json
import subprocess
import sys
from pathlib import Path
from threading import Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def test_invalid_messages_do_not_end_session():
    ping = {"jsonrpc": "2.0", "id": 0, "method": "ping"}
    frames = [b"{", b"\xff", b"NaN", b" " * (1024 * 1024 + 1) + json.dumps(ping).encode(),
              b"[]", b'{"jsonrpc":"2.0","id":1,"method":null}', json.dumps(ping).encode()]
    proc = subprocess.run(
        [sys.executable, "-m", "open_weather_mcp"],
        cwd=Path(__file__).resolve().parents[1] / "src",
        input=b"\n".join(frames) + b"\n", capture_output=True, timeout=10, check=True,
    )
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["error"]["code"] for r in replies[:-1]] == [-32700] * 3 + [-32600] * 3
    assert replies[-1] == {"jsonrpc": "2.0", "id": 0, "result": {}}


def test_real_handshake_notification_and_tool_error():
    messages = [
        {"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {
            "name": "get_simulation_weather", "arguments": {"location": "上海", "start_date": "2025-01-01"}}},
        {"id": "alive", "method": "ping"},
    ]
    payload = "".join(json.dumps({"jsonrpc": "2.0", **m}, ensure_ascii=False) + "\n" for m in messages)
    # Keep stdin open until the tool replies. EOF cancels outstanding calls.
    with subprocess.Popen(
        [sys.executable, "-m", "open_weather_mcp"],
        cwd=Path(__file__).resolve().parents[1] / "src",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as proc:
        timer = Timer(10, proc.kill)
        timer.start()
        try:
            proc.stdin.write(payload.encode())
            proc.stdin.flush()
            replies = [json.loads(proc.stdout.readline()) for _ in range(4)]
            proc.stdin.close()
            assert proc.wait(timeout=5) == 0
        finally:
            timer.cancel()
    assert len(replies) == 4
    results = {r["id"]: r["result"] for r in replies}
    assert len(results[2]["tools"]) == 9
    assert results[3]["isError"] and "end_date" in results[3]["content"][0]["text"]
    assert results["alive"] == {}


def test_request_traceback_stays_on_stderr(monkeypatch, capsys):
    import io
    from types import SimpleNamespace
    from open_weather_mcp import server

    def fail(self, message):
        raise RuntimeError("request failure")

    monkeypatch.setattr(server.Session, "handle", fail)
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"{}\n")))
    server.main()
    captured = capsys.readouterr()
    assert json.loads(captured.out)["error"]["code"] == -32603
    assert "Traceback" in captured.err and "request failure" in captured.err


def test_client_closes_output_pipe():
    with subprocess.Popen(
        [sys.executable, "-m", "open_weather_mcp"],
        cwd=Path(__file__).resolve().parents[1] / "src",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as proc:
        proc.stdout.close()
        proc.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
        assert proc.stderr.read() == b""
