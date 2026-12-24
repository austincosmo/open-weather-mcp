# Engineering review of weather exports and MCP behavior

[Reviewed snapshot](https://github.com/kirkzheng01/open-weather-mcp/tree/ca710c13c59936c9e23db3a717899700f1b24348) · [Changes since the previous review](https://github.com/kirkzheng01/open-weather-mcp/compare/7b6a91a...ca710c1)

**Release recommendation** — Keep simulation exports experimental until the leap-year, source attribution and dataset checks below pass. The latest change resolves the original one-hour EPW shift. Preserve that fix while bringing the other historical tools into agreement.

## What changed

- [EPW interval labels](../src/open_weather_mcp/epw.py#L29-L45) now place noon in hour 12 and midnight in hour 24 of the previous day. The exporter fetches extra boundary data and filters to the requested interval. TMY grouping and assembly follow the same convention.
- [Time conversion](../src/open_weather_mcp/timezones.py) now uses epoch timestamps and a fixed offset for each year. The header preserves fractional offsets such as +5.75. A one-day archive check for San Jose and Kathmandu returned 24 labels each, from 01:00 through the following midnight.
- Cross-year offset consistency remains open. The TMY loop retains the first year's metadata and the last year's offset. Check for changes before combining years. Report when zone data is unavailable and the code falls back to the API offset.

## 1. Before recommending simulation exports

| Finding | Evidence and impact | Acceptance test |
| --- | --- | --- |
| Actual-year leap flag | [The header](../src/open_weather_mcp/epw.py#L60) always says No. A synthetic 2024 export contained 8,784 rows including February 29. A reader following the flag can skip those records. | Verify 2023, 2024, a range crossing February 29 and a TMY. Match the flag to the calendar and rows, retain 8,760 TMY hours and update both READMEs and examples. |
| Archive provenance | [Archive requests](../src/open_weather_mcp/tools.py#L104-L109) omit the model while outputs claim ERA5. [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api) documents a blended Best Match default. This affects historical, simulation and both export tools. | Capture outbound parameters in tests. Explicitly select ERA5 wherever promised or label the actual selection policy in results and headers. Check variable availability and provider date limits, including the padded request at the start of 1940. |
| Incomplete or misaligned series | [TMY month validation](../src/open_weather_mcp/tmy.py#L86-L93) counts rows. Replacing the second timestamp in two identical synthetic years with the first yielded 8,760 output rows with 8,759 distinct labels. [Annual concatenation](../src/open_weather_mcp/tools.py#L381-L388) can shift a column if a year lacks that variable. | Validate expected timestamps and parallel series lengths before concatenation. Reject empty exports, gaps and duplicates. Test a missing middle-year variable. Report coverage by variable and establish minimum valid days for each scoring index. |
| Derived values with missing inputs | [Infrared estimation](../src/open_weather_mcp/epw.py#L83-L91) substitutes 20 °C and 10 °C when observations are absent. A missing pair yields about 341 W/m², indistinguishable from an estimate based on observations. | Emit the EPW missing value or explicitly flag an approved estimation policy. Test each missing input independently and together. |

Validate a generated file against the [EnergyPlus data dictionary](https://bigladdersoftware.com/epx/docs/24-1/auxiliary-programs/energyplus-weather-file-epw-data-dictionary.html) and run a reference building through EnergyPlus. Check warnings and hourly solar timing in addition to record counts.

## 2. Correct historical responses and summaries

**New regression — time units disagree with returned values.** A live hourly historical call for 2023-06-01 at 37.33, −121.89 with full detail returned ISO strings beginning at `2023-06-01T00:00` and `hourly_units.time = "unixtime"`. [Conversion](../src/open_weather_mcp/tools.py#L127-L141) changes the values while retaining upstream units. The historical and simulation response builders also discard the new time basis and offset. Return matching ISO units, time basis and offset in both tools. Test the public responses with numeric upstream timestamps.

**Boundary risk — summaries can include the wrong day.** Historical handlers convert the original window without the exporter's padding and trimming. A synthetic July 1 response starting at 07:00 UTC in Los Angeles produced June 30 and July 1 summaries after conversion to UTC−8. This fixture models a one-hour offset difference. The live San Jose sample did not show that split. [Aggregation](../src/open_weather_mcp/tools.py#L50-L80) also groups by timestamp prefix, assigning midnight precipitation to the next day.

Define the requested window for instantaneous and preceding-hour measurements. Share conversion and filtering logic where the contracts match. Test a midnight rain pulse, a month boundary, both DST seasons and agreement between simulation totals and EPW values for the same site and period.

## 3. Before unattended MCP use

1. **Validate arguments before network access.** [Simulation mode selection](../src/open_weather_mcp/tools.py#L246-L256) still falls back to a forecast for a single historical date. Require paired dates, ordered ranges, valid coordinate pairs, allowed enums and unambiguous export modes. Assert invalid calls make no upstream requests.
2. **Make file writes predictable.** Centralize the two [actual-year](../src/open_weather_mcp/tools.py#L331-L336) and [TMY](../src/open_weather_mcp/tools.py#L424-L429) write paths. Offer a configured export directory and a disable switch. Require explicit replacement consent and publish completed files atomically. Test that failed exports preserve existing files.
3. **Make the server resilient.** [JSON-RPC handling](../src/open_weather_mcp/server.py#L27-L70) echoes the requested protocol version and silently skips parse errors. Negotiate supported versions, validate envelopes, handle notifications correctly and test that a subsequent ping succeeds after an invalid request.
4. **Bound expensive work.** Annual downloads run sequentially in the request loop. Add an overall deadline, progress and cancellation. Categorize [HTTP errors](../src/open_weather_mcp/client.py#L24-L35), retry transient failures within a budget and limit inline payload size. Test a late upstream timeout and cancellation during a multi-year job.

## 4. Follow-up engineering work

- **Statistics and physics.** Use circular wind means (359° and 1° average near north), report valid versus expected degree-day hours, distinguish rain from total precipitation and document clear-sky infrared and opaque cloud assumptions.
- **TMY claims.** Describe the implementation as simplified weighted Finkelstein–Schafer selection. Compare selected months against a published reference before claiming TMY3 equivalence. Document omitted persistence and boundary processing.
- **Performance.** Precompute each sorted long-term distribution once per month and index. Use running summary statistics and benchmark 10- and 30-year records before adding concurrency or caching.
- **Maintenance.** Separate validation, aggregation and file output from tool registration. Introduce typed weather records and a single version source. Smoke-test the installed console script without source-path overrides. Preserve Unicode example filenames and align both READMEs on default summaries, units and provider terms.

## Verification procedure

1. Compare the pinned revisions and inspect the changed export, time conversion, TMY and test code against the original findings.
2. Run `uv run --no-project --with pytest python -m pytest -q` from the reviewed source tree. Python 3.12 passed all 21 tests. The environment emitted one external pytest deprecation warning.
3. Reuse the synthetic year generator in [test_tmy.py](../tests/test_tmy.py) for the leap and duplicate-hour cases. Exercise the public historical handler with the numeric July fixture described above.
4. Check the two one-day archive windows and the live historical response separately. Live provider results can change. No EnergyPlus run, long-record performance benchmark or independent TMY3 validation was performed.
