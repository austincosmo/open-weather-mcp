"""Local standard time conversion for Open-Meteo hourly data.

Open-Meteo resolves ``timezone=auto`` to a fixed UTC offset taken at
request time and applies it to the whole response, ignoring DST changes
inside the range. An EPW file exported in July for San Jose would be
labelled UTC-7 and the same file exported in December UTC-8, while EPW
expects local *standard* time year-round.

The fix: request ``timeformat=unixtime`` (timestamps are then true UTC
epoch seconds, and the response still carries the resolved IANA
timezone name), then convert epoch -> local standard time ourselves.
Use the most frequent monthly standard offset, removing signed DST
adjustments, except where tzdata encodes the same clock in two ways.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def offset_policy(tz_name: str, year: int) -> str:
    if tz_name in {"Europe/Dublin", "Eire"}:
        return "minimum_monthly_offset"
    if tz_name in {"Africa/Casablanca", "Africa/El_Aaiun"} and year >= 2018:
        return "morocco_annual_2026c"
    return "iana_monthly_standard_mode"


def standard_offset_hours(tz_name: str | None, year: int) -> float:
    """Resolve a fixed offset from the IANA rules for a single reference year."""
    if not tz_name:
        raise ValueError("Missing IANA timezone in weather response.")
    try:
        zone = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Cannot resolve {tz_name!r}. Check the zone name and install tzdata.") from exc
    # IANA 2026c, africa: the +01 base ran from 2018-10-28 to
    # 2026-09-20. Use the prevailing base for each calendar year.
    # Rearguard encodes +01 as positive DST, vanguard as standard time.
    # Keep earlier IANA history, including El Aaiun's -01 and Morocco's
    # 1984–85 +01 period, distinct.
    if offset_policy(tz_name, year) == "morocco_annual_2026c":
        return 1.0 if 2019 <= year <= 2026 else 0.0
    if offset_policy(tz_name, year) == "minimum_monthly_offset":
        # Irish winter may be encoded as negative DST.
        return min(datetime(year, month, 15, 12, tzinfo=zone).utcoffset()
                   for month in range(1, 13)).total_seconds() / 3600
    offsets = Counter()
    for month in range(1, 13):
        local = datetime(year, month, 15, 12, tzinfo=zone)
        offsets[local.utcoffset() - local.dst()] += 1
    return offsets.most_common(1)[0][0].total_seconds() / 3600


def hourly_to_local_standard(hourly: dict[str, list], tz_name: str | None,
                             year: int) -> tuple[dict[str, list], float]:
    """Rewrite unixtime hourly timestamps as local-standard-time ISO strings.

    Returns ``(hourly, standard_offset_hours)``. If timestamps are
    already ISO strings they are left untouched (assumed to already be
    local standard time, e.g. in tests/mocks).
    """
    offset = standard_offset_hours(tz_name, year)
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
