"""Validate archive records before writing or combining EPW data."""
from __future__ import annotations

import math
from datetime import datetime, timedelta

# Bounds in Open-Meteo archive units. Do not clamp invalid measurements.
BOUNDS = {
    "temperature_2m": (-100, 80), "dew_point_2m": (-120, 80),
    "relative_humidity_2m": (0, 100), "cloud_cover": (0, 100),
    "wind_direction_10m": (0, 360), "wind_speed_10m": (0, math.inf),
    "surface_pressure": (1, 1200), "precipitation": (0, math.inf),
    "shortwave_radiation": (0, math.inf), "diffuse_radiation": (0, math.inf),
    "direct_normal_irradiance": (0, math.inf),
}


def check_columns(hourly: dict[str, list]) -> None:
    """Check the raw shape before filtering can hide a truncated column."""
    times = hourly.get("time") if isinstance(hourly, dict) else None
    if not isinstance(times, list) or not times:
        raise ValueError("Archive returned no hourly timestamps.")
    # Epoch conversion formats to minutes. Reject sub-minute offsets before
    # those seconds can be silently discarded.
    numeric = type(times[0]) in (int, float)
    for t in times:
        if numeric:
            if type(t) not in (int, float) or not math.isfinite(t) or t % 60:
                raise ValueError(f"Invalid hourly timestamp {t!r}.")
        elif not isinstance(t, str):
            raise ValueError(f"Invalid hourly timestamp {t!r}.")
    for name in BOUNDS:
        series = hourly.get(name)
        if not isinstance(series, list) or len(series) != len(times):
            raise ValueError(f"Expected {len(times)} hourly values for {name}.")


def validate_values(name: str, times: list, values: list) -> None:
    low, high = BOUNDS[name]
    for stamp, value in zip(times, values):
        if value is None:
            continue
        if (type(value) not in (int, float) or not math.isfinite(value)
                or not low <= value <= high):
            raise ValueError(f"Invalid {name} at {stamp}: {value!r}.")


def validate_window(hourly: dict[str, list], start: datetime, end: datetime) -> None:
    """Require every interval ending in (start, end], in chronological order."""
    expected = (end - start).days * 24
    times = hourly["time"]
    if expected <= 0 or len(times) != expected:
        raise ValueError(f"Expected {expected} hours from {start.date()}, received {len(times)}.")
    for i, stamp in enumerate(times, 1):
        target = start + timedelta(hours=i)
        if datetime.fromisoformat(stamp) != target:
            raise ValueError(f"Expected hourly timestamp {target.isoformat()}, received {stamp}.")
    for name in BOUNDS:
        values = hourly[name]
        if all(v is None for v in values):
            raise ValueError(f"No observations for {name} from {start.date()}.")
        validate_values(name, times, values)


def quality_report(hourly: dict[str, list]) -> dict:
    """Report coverage of the emitted rows, including selected TMY months."""
    missing = {name: hourly[name].count(None) for name in BOUNDS}
    return {
        "hours": len(hourly["time"]),
        "missing_values": missing,
        "status": "partial" if any(missing.values()) else "complete",
    }
