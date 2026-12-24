"""Local standard time conversion for Open-Meteo hourly data.

Open-Meteo resolves ``timezone=auto`` to a fixed UTC offset taken at
request time and applies it to the whole response, ignoring DST changes
inside the range. An EPW file exported in July for San Jose would be
labelled UTC-7 and the same file exported in December UTC-8, while EPW
expects local *standard* time year-round.

The fix: request ``timeformat=unixtime`` (timestamps are then true UTC
epoch seconds, and the response still carries the resolved IANA
timezone name), then convert epoch -> local standard time ourselves.
Standard offset = the smallest UTC offset the zone uses during the
year (DST only ever adds time; this also works in the southern
hemisphere, where January is the DST season).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def standard_offset_hours(tz_name: str | None, year: int,
                          fallback_hours: float = 0.0) -> float:
    """Standard-time UTC offset (hours) for an IANA zone in ``year``."""
    if not tz_name:
        return fallback_hours
    try:
        zone = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        return fallback_hours
    offsets = []
    for month in range(1, 13):
        moment = datetime(year, month, 15, 12, tzinfo=timezone.utc)
        offset = moment.astimezone(zone).utcoffset()
        if offset is not None:
            offsets.append(offset.total_seconds() / 3600)
    return min(offsets) if offsets else fallback_hours


def hourly_to_local_standard(hourly: dict[str, list], tz_name: str | None,
                             year: int,
                             fallback_offset_hours: float = 0.0) -> tuple[dict[str, list], float]:
    """Rewrite unixtime hourly timestamps as local-standard-time ISO strings.

    Returns ``(hourly, standard_offset_hours)``. If timestamps are
    already ISO strings they are left untouched (assumed to already be
    local standard time, e.g. in tests/mocks).
    """
    offset = standard_offset_hours(tz_name, year, fallback_offset_hours)
    times = hourly.get("time") or []
    if not times or not isinstance(times[0], (int, float)):
        return hourly, offset
    shift = timedelta(hours=offset)
    converted = dict(hourly)
    converted["time"] = [
        (datetime.fromtimestamp(float(stamp), tz=timezone.utc).replace(tzinfo=None)
         + shift).isoformat(timespec="minutes")
        for stamp in times
    ]
    return converted, offset
