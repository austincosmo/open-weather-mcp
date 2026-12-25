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

## Preparing a release

Keep the changelog unreleased until the owner approves a release. Build from
a clean checkout of the reviewed commit. Use a fresh output directory to
avoid mixing versions.

```bash
python -m pytest -q
python -m build --outdir dist
python -m twine check --strict dist/*
```

Install the wheel and source distribution separately in clean environments.
From outside the checkout, run the installed `open-weather-mcp` command,
initialize the session and check `tools/list`. Check that both distributions
contain the MIT license and the README ownership marker in their long
descriptions. Exclude credentials, weather data and station catalogs.

Building does not authorize tagging or publishing. After owner approval and
publication, verify the package version, hashes and description on production
PyPI before submitting any [MCP Registry metadata](https://modelcontextprotocol.io/registry/package-types#pypi-packages).
Use GitHub authentication for `io.github.kirkzheng01/open-weather-mcp` and
match that name exactly to the published `mcp-name:` marker. The registry
is in preview. Recheck its requirements before the first submission.

After Cosmo merges and the owner explicitly approves publishing, pushing a
`v*` tag such as `v0.2.0` to `kirkzheng01/open-weather-mcp` starts
`.github/workflows/publish.yml`. The tag must match the package version.
Only the publish job can request an OIDC token for the `pypi` environment.
Configure environment reviewers and tag restrictions in GitHub before release.
The PyPI distribution and Registry package identifier are
`epw-weather-mcp`. Keep the command `open-weather-mcp` and Registry server
name `io.github.kirkzheng01/open-weather-mcp`.

For each release update both versions in the root `server.json` and the
uvx examples in both READMEs. Run `mcp-publisher validate` from the root.
Check a clean install from production PyPI and verify the ownership marker
before submitting a Registry update. Validation alone does not test client
launch commands. Check that the client can run the documented executable.
