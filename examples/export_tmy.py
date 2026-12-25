#!/usr/bin/env python3
"""Export a TMY typical-year EPW weather file without an MCP client.

Usage:
    PYTHONPATH=src python3 examples/export_tmy.py "San Jose, California"
    PYTHONPATH=src python3 examples/export_tmy.py "Phoenix, AZ" 2011 2020
    PYTHONPATH=src python3 examples/export_tmy.py "Shanghai" 2011 2020 shanghai-tmy.epw

With no years given, the record is the last ten complete years. The
most typical occurrence of each calendar month in the record is
selected with a simplified Sandia-style Finkelstein-Schafer ranking
(original Sandia weights; not TMY3, which adds a direct-normal index,
persistence checks and boundary smoothing) and concatenated into one
8760-hour EPW ready to load in
EnergyPlus / OpenStudio / DesignBuilder. The source year chosen for
each month is printed and recorded in the file header.

This is ERA5 grid-cell data, not a station TMY: use it for typical
annual energy where no TMY station exists, not where a jurisdiction
prescribes a specific compliance weather file. For a specific actual
year instead, see examples/export_epw.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from open_weather_mcp.exports import location_slug  # noqa: E402
from open_weather_mcp.tools import export_tmy_epw_weather  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 4, 5):
        print(__doc__)
        return 2
    location = argv[1]
    args: dict = {"location": location}
    if len(argv) >= 4:
        args["start_year"], args["end_year"] = int(argv[2]), int(argv[3])
    if len(argv) == 5:
        output = argv[4]
    else:
        output = f"{location_slug(location)}-tmy.epw"
    args["output_path"] = output
    result = export_tmy_epw_weather(args)
    print(f"Wrote {result['output_path']} ({result['hourly_rows']} hours, "
          f"reference year {result['reference_year']})")
    months = ", ".join(
        f"{entry['month']:02d}:{entry['source_year']}"
        for entry in result["selected_months"]
    )
    print(f"Source year by month (Jan-Dec): {months}")
    print(result["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
