# Contributing

Thanks for helping improve open-weather-mcp.

## Development

Use Python 3.10+ with system IANA time zone data or install `tzdata`. Run the server directly:

```bash
PYTHONPATH=src python3 -m open_weather_mcp
```

Run tests with `python3 -m pytest tests/` (tests mock the network where
possible. For live checks, follow the [Open-Meteo terms](https://open-meteo.com/en/terms)
for the rate-limited, non-commercial free API).

## Guidelines

- Use the standard library for runtime code. Windows needs the `tzdata` database.
- Every tool accepts a place name (`location`) or coordinates
  (`latitude` + `longitude`).
- Simulation-facing tools return SI units; human-facing tools may offer
  `units: "imperial"`.
- New tools need a test and a README table row.

## Pull requests

Small, focused PRs are easiest to review. Describe what changed and how
you verified it (test output or a live tool call).
