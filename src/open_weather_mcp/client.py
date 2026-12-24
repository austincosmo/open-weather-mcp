"""Thin client for the Open-Meteo APIs (free, no API key required).

Data: https://open-meteo.com — CC BY 4.0.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_MODEL = "era5"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
CLIMATE_URL = "https://climate-api.open-meteo.com/v1/climate"

USER_AGENT = "open-weather-mcp/0.1.0 (+https://github.com/kirkzheng01/open-weather-mcp)"


class OpenMeteoError(RuntimeError):
    pass


def _get(url: str, params: dict[str, Any]) -> dict[str, Any]:
    clean = {k: v for k, v in params.items() if v is not None}
    query = urllib.parse.urlencode(clean, doseq=True)
    req = urllib.request.Request(f"{url}?{query}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # network / HTTP / JSON
        raise OpenMeteoError(f"Open-Meteo request failed: {exc}") from exc
    if isinstance(data, dict) and data.get("error"):
        raise OpenMeteoError(str(data.get("reason", "Open-Meteo returned an error")))
    return data


def geocode(name: str, count: int = 5, language: str = "en") -> dict[str, Any]:
    return _get(GEOCODING_URL, {"name": name, "count": count, "language": language, "format": "json"})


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
