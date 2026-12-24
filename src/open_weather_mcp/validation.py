"""Validate the flat tool schemas and cross-field rules before any I/O."""
from __future__ import annotations

import math
from datetime import date
from typing import Any


def validate(args: dict[str, Any], schema: dict[str, Any]) -> None:
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be an object.")
    properties = schema["properties"]
    for field in schema.get("required", ()):
        if field not in args:
            raise ValueError(f"Missing required argument: {field}.")
    for key, value in args.items():
        if key not in properties:
            raise ValueError(f"Unknown argument: {key}.")
        spec = properties[key]
        kind = spec["type"]
        if kind == "string":
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{key} must be a non-empty string.")
            if "enum" in spec and value not in spec["enum"]:
                raise ValueError(f"{key} must be one of {spec['enum']}.")
        elif kind == "boolean":
            if type(value) is not bool:
                raise ValueError(f"{key} must be a boolean.")
        else:
            if kind == "integer" and type(value) is not int:
                raise ValueError(f"{key} must be an integer.")
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"{key} must be a finite number.")
            if not spec.get("minimum", -math.inf) <= value <= spec.get("maximum", math.inf):
                raise ValueError(f"{key} is outside the supported range.")

    if "location" in properties:
        coords = {"latitude", "longitude"} & args.keys()
        if len(coords) == 1 or ("location" in args) == bool(coords):
            raise ValueError("Provide either location or both latitude and longitude.")

    has_dates = "start_date" in args or "end_date" in args
    if "year" in properties and ("year" in args) == has_dates:
        raise ValueError("Provide either year or a start_date/end_date pair.")
    if "year" in args and args["year"] >= date.today().year:
        raise ValueError("year must be complete. Use a date range for a partial year.")
    if not has_dates:
        return
    if not {"start_date", "end_date"} <= args.keys():
        raise ValueError("Provide both start_date and end_date.")
    if "days" in args or "past_days" in args:
        raise ValueError("Forecast options cannot be combined with historical dates.")
    start, end = (_parse_date(args[key]) for key in ("start_date", "end_date"))
    if end < start:
        raise ValueError("end_date must be on or after start_date.")
    if "models" in properties:
        if start.year < 1950 or end.year > 2050:
            raise ValueError("Climate dates must be within 1950–2050.")
    elif start.year < 1940 or end > date.today():
        raise ValueError("Archive dates must be between 1940-01-01 and today.")
    if "year" in properties and (end.year, end.month, end.day) >= (start.year + 1, start.month, start.day):
        raise ValueError("An EPW range cannot exceed one year including both dates.")


def _parse_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except ValueError:
        pass
    raise ValueError(f"Expected a valid YYYY-MM-DD date, got {value!r}.")
