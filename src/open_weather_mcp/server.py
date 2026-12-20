"""MCP server over stdio (JSON-RPC 2.0), zero dependencies.

Implements the Model Context Protocol lifecycle: initialize, tools/list,
tools/call, ping. Works with Claude Code, Claude Desktop, Cursor, OpenCode,
and any other MCP client that launches a stdio server.
"""
from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__
from .tools import HANDLERS, public_tool_list

PROTOCOL_VERSION = "2024-11-05"


def _result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method", "")
    req_id = message.get("id")
    params = message.get("params") or {}

    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return _result(req_id, {
            "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "open-weather-mcp", "version": __version__},
        })
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": public_tool_list()})
    if method == "tools/call":
        name = params.get("name", "")
        handler = HANDLERS.get(name)
        if handler is None:
            return _error(req_id, -32602, f"Unknown tool: {name}")
        try:
            data = handler(params.get("arguments") or {})
            text = json.dumps(data, ensure_ascii=False)
            return _result(req_id, {"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as exc:
            return _result(req_id, {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True})
    return _error(req_id, -32601, f"Method not found: {method}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(message)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
