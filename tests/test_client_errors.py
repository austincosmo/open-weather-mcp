"""Offline checks for upstream failures and the bounded GET retry policy."""
import io
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import client


def http_error(code, body=b""):
    return HTTPError(client.FORECAST_URL, code, "error", {"Retry-After": "42"}, io.BytesIO(body))


def responses(monkeypatch, *items):
    queue = list(items)
    calls = []

    def open_url(request, timeout):
        calls.append(request.full_url)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return io.BytesIO(item)

    monkeypatch.setattr(client.urllib.request, "urlopen", open_url)
    monkeypatch.setattr(client.time, "sleep", lambda delay: None)
    return calls


@pytest.mark.parametrize("item, reason", [
    (http_error(400, b'{"reason":"Invalid date"}'), "HTTP 400: Invalid date"),
    (http_error(403, b"<html>internal details</html>"), "HTTP 403"),
    (http_error(429), "rate limited.*42 seconds"),
    (b'{"error":true,"reason":"Bad model"}', "Bad model"),
    (b"[]", "response object"),
    (b"{", "invalid JSON"),
    (b"\xff", "invalid JSON"),
    (URLError("internal details"), "connection failed"),
])
def test_non_retryable_errors(monkeypatch, item, reason):
    calls = responses(monkeypatch, item)
    with pytest.raises(client.OpenMeteoError, match=reason) as error:
        client.forecast(1, 2)
    assert len(calls) == 1
    assert "internal details" not in str(error.value)
    if isinstance(item, HTTPError):
        assert error.value.__cause__ is item
        assert item.closed


@pytest.mark.parametrize("first", [TimeoutError(), URLError(TimeoutError()), ConnectionResetError(),
                                   http_error(502), http_error(503), http_error(504)])
def test_transient_get_retried_once(monkeypatch, first):
    calls = responses(monkeypatch, first, b'{"latitude":1}')
    assert client.forecast(1, 2) == {"latitude": 1}
    assert len(calls) == 2 and calls[0] == calls[1]


def test_retry_limit(monkeypatch):
    calls = responses(monkeypatch, TimeoutError(), TimeoutError())
    with pytest.raises(client.OpenMeteoError, match="timed out"):
        client.forecast(1, 2)
    assert len(calls) == 2
