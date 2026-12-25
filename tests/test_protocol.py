"""Exercise session state, notification semantics and cooperative cancellation."""
import sys
from pathlib import Path
from threading import Event

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import operation, server
from open_weather_mcp.client import OpenMeteoError
from open_weather_mcp.exports import finish_export


def request(method, params=None, request_id=1):
    return {"jsonrpc": "2.0", "method": method, "id": request_id,
            "params": {} if params is None else params}


def initialize(version=server.PROTOCOL_VERSION):
    return request("initialize", {"protocolVersion": version, "capabilities": {},
                                  "clientInfo": {"name": "test", "version": "1"}})


INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def ready(send=None):
    session = server.Session(send)
    session.handle(initialize())
    session.handle(INITIALIZED)
    return session


@pytest.mark.parametrize("version", [*server.SUPPORTED, "2099-01-01"])
def test_negotiation_and_lifecycle(version):
    session = server.Session()
    assert session.handle(INITIALIZED) is None
    assert session.handle(request("tools/list"))["error"]["code"] == -32002
    assert session.handle(request("initialize"))["error"]["code"] == -32602
    init = session.handle(initialize(version))["result"]
    assert init["protocolVersion"] == (version if version in server.SUPPORTED else server.PROTOCOL_VERSION)
    assert session.handle(request("tools/list"))["error"]["code"] == -32002
    assert session.handle(INITIALIZED) is None
    assert session.handle(initialize())["error"]["code"] == -32600
    tools = session.handle(request("tools/list"))["result"]["tools"]
    if version == "2024-11-05":
        assert all("annotations" not in t for t in tools)
    else:
        for tool in tools:
            writes = tool["name"].startswith("export_")
            assert tool["annotations"]["readOnlyHint"] is not writes
            assert tool["annotations"]["destructiveHint"] is writes


@pytest.mark.parametrize("bad, code", [
    (None, -32600), ([], -32600), ({}, -32600), (request(None), -32600),
    (request("ping", request_id=True), -32600), (request("ping", request_id=None), -32600),
    (request("ping", []), -32602), (request("bogus"), -32601),
    (request("tools/call", {"name": []}), -32602),
    (request("tools/call", {"name": "get_forecast", "arguments": []}), -32602),
    (request("tools/call", {"name": "get_forecast", "_meta": []}), -32602),
])
def test_bad_messages_are_isolated(bad, code):
    session = ready()
    assert session.handle(bad)["error"]["code"] == code
    assert session.handle(request("ping", request_id="ok"))["id"] == "ok"


def test_notifications_are_silent_and_never_dispatch(monkeypatch):
    session = ready()
    monkeypatch.setitem(server.HANDLERS, "test", lambda _: pytest.fail("unexpected dispatch"))
    for method in ("ping", "tools/call", "unknown", "notifications/cancelled"):
        assert session.handle({"jsonrpc": "2.0", "method": method, "params": {"name": "test"}}) is None


def test_tool_error_recovery(monkeypatch):
    session = ready()

    def fail(args):
        raise OpenMeteoError("Open-Meteo HTTP 400: Invalid date")

    monkeypatch.setitem(server.HANDLERS, "test", fail)
    result = session.handle(request("tools/call", {"name": "test"}))["result"]
    assert result["isError"] and "Invalid date" in result["content"][0]["text"]
    monkeypatch.setitem(server.HANDLERS, "test", lambda _: 1 / 0)
    assert session.handle(request("tools/call", {"name": "test"}))["error"]["code"] == -32603
    monkeypatch.setitem(server.HANDLERS, "test", lambda _: {"ok": True})
    assert not session.handle(request("tools/call", {"name": "test"}))["result"]["isError"]


def test_progress_ping_and_cancel_before_publish(monkeypatch, tmp_path):
    started, release = Event(), Event()
    messages = []
    session = ready(messages.append)
    target = tmp_path / "cancelled.epw"

    def slow(args):
        operation.report(1, 3)
        started.set()
        release.wait(5)
        return finish_export({}, "data", target, overwrite=False)

    monkeypatch.setitem(server.HANDLERS, "slow", slow)
    monkeypatch.setitem(server.HANDLERS, "fast", lambda _: {"ok": True})
    call = request("tools/call", {"name": "slow", "_meta": {"progressToken": 0}}, "job")
    try:
        assert session.handle(call) is None
        assert started.wait(5)
        assert session.handle(request("ping", request_id=42))["result"] == {}
        assert session.handle(call)["error"]["code"] == -32600
        assert session.handle({"jsonrpc": "2.0", "method": "notifications/cancelled",
                               "params": {"requestId": "job"}}) is None
        assert session.handle(request("tools/call", {"name": "fast"}, 99)) is None
    finally:
        release.set()
        session.close()
    assert not target.exists()
    progress, reply = messages
    assert progress["method"] == "notifications/progress"
    assert progress["params"] == {"progressToken": 0, "progress": 1, "total": 3}
    assert reply["id"] == 99 and not reply["result"]["isError"]


def test_bounded_queue_and_cancelled_queued_call(monkeypatch):
    started, release = Event(), Event()
    messages = []
    session = ready(messages.append)
    invoked = []

    def slow(args):
        invoked.append(args)
        started.set()
        release.wait(5)
        return {"ok": True}

    monkeypatch.setattr(server, "MAX_PENDING", 2)
    monkeypatch.setitem(server.HANDLERS, "slow", slow)
    try:
        assert session.handle(request("tools/call", {"name": "slow"}, 10)) is None
        assert started.wait(5)
        assert session.handle(request("tools/call", {"name": "slow"}, 11)) is None
        overflow = session.handle(request("tools/call", {"name": "slow"}, 12))
        assert overflow["error"]["code"] == -32000
        session.handle({"jsonrpc": "2.0", "method": "notifications/cancelled",
                        "params": {"requestId": 11}})
    finally:
        release.set()
        session.close()
    assert invoked == [{}]
    assert [reply["id"] for reply in messages] == [10]


@pytest.mark.parametrize("name, options", [
    ("export_epw_weather", {"year": 2024}),
    ("export_epw_weather", {"start_date": "2024-01-01", "end_date": "2024-02-01"}),
    ("export_tmy_epw_weather", {}),
])
def test_large_inline_exports_fail_before_network(monkeypatch, name, options):
    from open_weather_mcp import client

    monkeypatch.setattr(client, "_get", lambda *_: pytest.fail("unexpected network"))
    session = ready()
    result = session.handle(request("tools/call", {
        "name": name, "arguments": {"location": "上海", **options},
    }))["result"]
    assert result["isError"] and "output_path" in result["content"][0]["text"]
    assert operation.session.get() is None
    assert session.handle(request("ping"))["result"] == {}


def test_result_limit_counts_utf8_and_recovers(monkeypatch):
    import json

    session = ready()
    call = request("tools/call", {"name": "test"})
    # JSON quotes take two bytes. A Han character takes three UTF-8 bytes.
    payload = "中" + "x" * (server.MAX_RESULT_BYTES - 5)
    monkeypatch.setitem(server.HANDLERS, "test", lambda _: payload)
    text = session.handle(call)["result"]["content"][0]["text"]
    assert len(text.encode()) == server.MAX_RESULT_BYTES and json.loads(text) == payload
    payload += "x"
    result = session.handle(call)["result"]
    assert result["isError"] and "256 KiB" in result["content"][0]["text"]
    assert "中" not in result["content"][0]["text"]
    payload = "ok"
    assert not session.handle(call)["result"]["isError"]


def test_oversized_tool_errors_are_bounded(monkeypatch):
    def fail(_):
        raise ValueError("中" * server.MAX_RESULT_BYTES)

    monkeypatch.setitem(server.HANDLERS, "test", fail)
    result = ready().handle(request("tools/call", {"name": "test"}))["result"]
    assert result["isError"] and len(result["content"][0]["text"].encode()) < 200
