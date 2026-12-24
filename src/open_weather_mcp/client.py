"""Thin client for the Open-Meteo APIs (rate-limited, non-commercial free tier).

Data: https://open-meteo.com — CC BY 4.0.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError, URLError

from . import __version__, operation

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_MODEL = "era5"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
CLIMATE_URL = "https://climate-api.open-meteo.com/v1/climate"

USER_AGENT = f"open-weather-mcp/{__version__} (+https://github.com/kirkzheng01/open-weather-mcp)"


class OpenMeteoError(RuntimeError):
    pass


def _reason(data: Any) -> str:
    reason = data.get("reason") if isinstance(data, dict) else None
    return " ".join(reason.split())[:300] if isinstance(reason, str) else ""


def _http_error(exc: HTTPError) -> OpenMeteoError:
    try:
        with exc:
            reason = _reason(json.loads(exc.read(8192)))
    except (ValueError, RecursionError, OSError, HTTPException):
        reason = ""
    status = f"Open-Meteo HTTP {exc.code}"
    if exc.code == 429:
        status += " (rate limited)"
        delay = exc.headers.get("Retry-After") if exc.headers else None
        if delay and delay.isdecimal() and len(delay) <= 8:
            status += f". Retry after {delay} seconds"
    return OpenMeteoError(f"{status}: {reason}" if reason else status)


def _get(url: str, params: dict[str, Any]) -> dict[str, Any]:
    clean = {k: v for k, v in params.items() if v is not None}
    query = urllib.parse.urlencode(clean, doseq=True)
    req = urllib.request.Request(f"{url}?{query}", headers={"User-Agent": USER_AGENT})
    # Retry a transient GET once. Never replay a tool or filesystem operation.
    for attempt in range(2):
        operation.checkpoint()
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
            break
        except HTTPError as exc:
            error = _http_error(exc)
            if attempt or exc.code not in (502, 503, 504):
                raise error from exc
        except (OSError, HTTPException) as exc:
            cause = exc.reason if isinstance(exc, URLError) else exc
            if not isinstance(cause, (TimeoutError, ConnectionError)):
                raise OpenMeteoError("Open-Meteo connection failed.") from exc
            if attempt:
                message = "timed out" if isinstance(cause, TimeoutError) else "connection failed"
                raise OpenMeteoError(f"Open-Meteo request {message}.") from exc
        time.sleep(0.25)
    operation.checkpoint()
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise OpenMeteoError("Open-Meteo returned invalid JSON.") from exc
    if not isinstance(data, dict):
        raise OpenMeteoError("Expected an Open-Meteo response object.")
    if data.get("error"):
        raise OpenMeteoError(_reason(data) or "Open-Meteo returned an error.")
    return data


_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002fa1f]")


def geocode(name: str, count: int = 5, language: str | None = None) -> dict[str, Any]:
    name = name.strip()
    # Open-Meteo uses language for matching as well as for result labels.
    if language is None:
        language = "zh" if _HAN.search(name) else "en"
    params = {"count": count, "language": language, "format": "json"}
    if language != "zh":
        return _get(GEOCODING_URL, {**params, "name": name})

    # Preserve an explicit country qualifier as a provider-side filter.
    countries = ("中国", "中國")
    city, _, country = name.replace("，", ",").rpartition(",")
    if country.strip() in countries and city.strip():
        name = city.strip()
        params["countryCode"] = "CN"
    elif name.startswith(countries) and len(name) > 2:
        name = name[2:].strip().removeprefix(",").removeprefix("，").strip()
        params["countryCode"] = "CN"
    if name in ("臺北", "臺北市"):
        name = name.replace("臺", "台")
    if len(name) >= 2 and all(_HAN.fullmatch(c) for c in name):
        # 上海市 can match an unrelated place before 上海. Some cities
        # (e.g. 台北市) are instead indexed only with the suffix.
        short = name[:-1] if len(name) > 2 and name.endswith("市") else name
        data = _get(GEOCODING_URL, {**params, "name": short})
        if data.get("results") or (short == name and name.endswith("市")):
            return data
        name = short + "市"
    return _get(GEOCODING_URL, {**params, "name": name})


def resolve_location(location: str | None, latitude: float | None, longitude: float | None) -> tuple[float, float, str | None]:
    """Return (latitude, longitude, resolved_name) from a name or coordinates."""
    if latitude is not None and longitude is not None:
        return float(latitude), float(longitude), None
    if not location:
        raise OpenMeteoError("Provide either 'location' (place name) or both 'latitude' and 'longitude'.")
    results = geocode(location, count=1).get("results") or []
    if not results:
        raise OpenMeteoError(f"No place found for '{location}'.")
    top = results[0]
    label = ", ".join(str(top[k]) for k in ("name", "admin1", "country") if top.get(k))
    return float(top["latitude"]), float(top["longitude"]), label


def forecast(latitude: float, longitude: float, **params: Any) -> dict[str, Any]:
    return _get(FORECAST_URL, {"latitude": latitude, "longitude": longitude, **params})


def archive(latitude: float, longitude: float, start_date: str, end_date: str, **params: Any) -> dict[str, Any]:
    return _get(ARCHIVE_URL, {
        "latitude": latitude, "longitude": longitude,
        "start_date": start_date, "end_date": end_date, **params,
        "models": ARCHIVE_MODEL,
    })


def climate(latitude: float, longitude: float, start_date: str, end_date: str, models: str, **params: Any) -> dict[str, Any]:
    return _get(CLIMATE_URL, {
        "latitude": latitude, "longitude": longitude,
        "start_date": start_date, "end_date": end_date, "models": models, **params,
    })
