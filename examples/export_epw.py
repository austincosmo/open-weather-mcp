#!/usr/bin/env python3
"""Export an actual-year EPW weather file without an MCP client.

Usage:
    PYTHONPATH=src python3 examples/export_epw.py "San Jose, California" 2025 san-jose-2025.epw
    PYTHONPATH=src python3 examples/export_epw.py "Phoenix, AZ" 2024   # writes phoenix-az-2024.epw

The file is ERA5 reanalysis for that calendar year (8760 hours, or 8784 in leap years), ready to
load in EnergyPlus / OpenStudio / DesignBuilder. It is actual-year data,
not a TMY typical year — see examples/epw-quickstart.md for when that
matters and how to load the file in each simulator.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from open_weather_mcp.exports import location_slug  # noqa: E402
from open_weather_mcp.tools import export_epw_weather  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    location, year = argv[1], int(argv[2])
    if len(argv) == 4:
        output = argv[3]
    else:
        output = f"{location_slug(location)}-{year}.epw"
    result = export_epw_weather(
        {"location": location, "year": year, "output_path": output}
    )
    print(f"Wrote {result['output_path']} ({result['hourly_rows']} hours)")
    print(result["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
