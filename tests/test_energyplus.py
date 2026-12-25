"""Run the real EnergyPlus weather reader against both public EPW exporters."""
import calendar
import csv
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import tools

# No building loads or sizing. One timestep per hour avoids interpolation.
MODEL = """\
Version,25.2;
SimulationControl,No,No,No,No,Yes;
Building,Weather Test;
GlobalGeometryRules,UpperLeftCorner,Counterclockwise,Relative;
Timestep,1;
RunPeriod,Annual,1,1,{year},12,31,{year},,No,No,No,Yes,Yes;
Output:Variable,*,Site Outdoor Air Drybulb Temperature,Hourly;
Output:Variable,*,Site Horizontal Infrared Radiation Rate per Area,Hourly;
OutputControl:Files,Yes;
"""


def archive(lat, lon, start, end, **kwargs):
    """Padded local days as epoch seconds, including the next midnight."""
    zone = timezone(timedelta(hours=8))
    begin = datetime.fromisoformat(start).replace(tzinfo=zone)
    days = (datetime.fromisoformat(end).date() - begin.date()).days + 1
    count = days * 24
    hourly = {key: [0] * count for key in kwargs["hourly"].split(",")}
    hourly.update(
        time=[int(begin.timestamp()) + 3600 * i for i in range(count)],
        temperature_2m=[15 + (i % 24) / 10 for i in range(count)],
        dew_point_2m=[10] * count,
        relative_humidity_2m=[70] * count,
        cloud_cover=[100 if i % 2 else 0 for i in range(count)],
        surface_pressure=[1013] * count,
    )
    return {"latitude": lat, "longitude": lon, "elevation": 8,
            "timezone": "Asia/Shanghai", "hourly": hourly}


@pytest.mark.parametrize("year, typical", [(2023, False), (2024, False), (2023, True)],
                         ids=["common", "leap", "tmy"])
def test_energyplus_weather_year(tmp_path, monkeypatch, year, typical):
    binary = os.environ.get("ENERGYPLUS_EXE")
    if not binary:
        pytest.skip("Set ENERGYPLUS_EXE to the EnergyPlus 25.2 executable")
    monkeypatch.setenv("OPEN_WEATHER_MCP_EXPORT_DIR", str(tmp_path))
    monkeypatch.setattr(tools.client, "archive", archive)
    args = {"latitude": 31.23, "longitude": 121.47, "output_path": "上海.epw"}
    if typical:
        result = tools.export_tmy_epw_weather({
            **args, "start_year": 2022, "end_year": 2024, "reference_year": year,
        })
    else:
        result = tools.export_epw_weather({**args, "year": year})

    epw = Path(result["output_path"])
    model = tmp_path / "weather.idf"
    model.write_text(MODEL.format(year=year), encoding="ascii")
    run = subprocess.run(
        [str(Path(binary).resolve()), "-w", str(epw), str(model)],
        cwd=tmp_path, capture_output=True, text=True, errors="replace", timeout=90,
    )
    log = tmp_path / "eplusout.err"
    errors = log.read_text(errors="replace") if log.exists() else ""
    assert run.returncode == 0 and "EnergyPlus Completed Successfully" in errors, (
        run.stdout + run.stderr + errors
    )
    assert "** Severe" not in errors and "**  Fatal" not in errors, errors

    with epw.open(encoding="utf-8") as source:
        rows = list(csv.reader(source))[8:]
    with (tmp_path / "eplusout.csv").open(encoding="utf-8-sig") as output:
        header, *reported = csv.reader(output)
    dry = header.index("Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)")
    infrared = header.index("Environment:Site Horizontal Infrared Radiation Rate per Area [W/m2](Hourly)")
    hours = 8784 if calendar.isleap(year) else 8760
    assert len(rows) == len(reported) == hours
    for i, (row, actual) in enumerate(zip(rows, reported)):
        day = datetime(year, 1, 1) + timedelta(days=i // 24)
        hour = i % 24 + 1
        assert list(map(int, row[:4])) == [year, day.month, day.day, hour]
        assert actual[0].split() == [day.strftime("%m/%d"), f"{hour:02}:00:00"]
        assert float(actual[dry]) == float(row[6]) == 15 + (hour % 24) / 10, i
        assert float(actual[infrared]) == float(row[12]), i
        assert 0 < float(actual[infrared]) < 9999, i
