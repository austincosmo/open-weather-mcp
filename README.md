# open-weather-mcp

Open-source weather data MCP server for AI agents — current conditions,
forecasts, historical climate data, and hourly weather in the variables a
building energy model actually consumes.

Built by [Digital Energy Studio](https://digitalenergy.work) for
[Cloud EnergyPlus](https://energyplus.digitalenergy.work) workflows, and
useful for any agent that needs weather: HVAC sizing, load estimation,
solar analysis, or just "do I need a jacket".

- **Data**: [Open-Meteo](https://open-meteo.com) — free, no API key
  (forecast, ERA5 archive from 1940, CMIP6 climate projections).
- **Zero dependencies**: pure Python 3.10+ standard library, stdio transport.
- **Plain-language locations**: pass a place name (`"San Jose, California"`,
  `"Shanghai"`) or exact coordinates for a simulation site.

## Tools

| Tool | What it returns |
|---|---|
| `geocode_location` | Place name → coordinates, country, timezone |
| `get_current_weather` | Temperature, humidity, wind, pressure, precipitation, cloud cover |
| `get_forecast` | Hourly + daily forecast, 1–16 days, incl. solar radiation |
| `get_historical_weather` | ERA5 reanalysis for a date range (daily or hourly) |
| `get_simulation_weather` | Hourly dry-bulb, humidity, dew point, wind, pressure, global/direct/diffuse solar, precipitation, cloud cover + heating/cooling degree-days |
| `export_epw_weather` | A ready-to-load **EPW** file (8760 h for a full year) for EnergyPlus / OpenStudio / DesignBuilder |
| `get_climate_projection` | Downscaled CMIP6 daily data (1950–2050) for future-climate analysis |

`get_simulation_weather` is the energy-simulation workhorse: give it a site
and a date range and it returns the hourly series an EnergyPlus/OpenStudio
model needs, plus degree-days at your chosen base temperatures for quick
HVAC sanity checks.

`export_epw_weather` goes one step further and writes the industry-standard
**EPW** file itself — 8 header lines + 35-field hourly rows — from ERA5
reanalysis for any historical year, so an agent can hand simulation
software a weather file for a site that has no TMY station nearby.
(Actual-year data, not a TMY typical year; fields Open-Meteo lacks use
EPW missing-value codes.)

## Install

```bash
pip install git+https://github.com/austincosmo/open-weather-mcp.git
# or, from a clone:
pip install .
```

Or run without installing:

```bash
PYTHONPATH=src python3 -m open_weather_mcp
```

## Use with an MCP client

Claude Code:

```bash
claude mcp add open-weather -- open-weather-mcp
```

Claude Desktop / Cursor / other stdio clients:

```json
{
  "mcpServers": {
    "open-weather": {
      "command": "open-weather-mcp"
    }
  }
}
```

Then ask your agent things like:

- "What's the weather in San Jose right now?"
- "Get hourly simulation weather for Phoenix, AZ for July 2025 and tell me
  the cooling degree-days."
- "Compare January heating degree-days in Chicago vs. Seattle over the
  last five years."

## Examples

- [`examples/epw-quickstart.md`](examples/epw-quickstart.md) — generate an
  EPW for any site and load it in EnergyPlus / OpenStudio / DesignBuilder,
  including actual-year vs. TMY guidance.
- [`examples/export_epw.py`](examples/export_epw.py) — the same export as a
  plain script, no MCP client needed.

## Development

```bash
python3 -m pytest tests/
```

## License

MIT. Weather data © Open-Meteo, CC BY 4.0.
