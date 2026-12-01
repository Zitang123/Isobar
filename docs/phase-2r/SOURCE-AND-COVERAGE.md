# Historical acquisition and eligibility

**Actual result on 1 December 2026.** All 15 provider responses reproduced from private storage. They comprise 544,220 bytes and 3,016 returned rows, including forecast versions and horizons outside the five delivery days. The five days yielded 120 distinct forecast keys, 240 wind observations and 240 price observations after selection. Each case was registered as outcome-exposed before acquisition. [Exact requests, retrievals and hashes](source-ledger.json) · [All selected native row commitments](native-lineage.json) · [Independent sample traces](independent-review.json)

| Delivery day and role | Origin UTC (D−1) | Latest eligible publication UTC (D−1) | Forecast rows returned | Selected hours | FUELHH halves | DISEBSP halves | Negative price halves |
|---|---|---|---:|---:|---:|---:|---:|
| 2024-01-01, candidate archive edge | 10:00 | 09:30 | 392 | 24 | 48 | 48 | 4 |
| 2024-03-31, clocks forward | 10:00 | 09:30 | 384 | 23 | 46 | 46 | 0 |
| 2024-10-27, clocks back | 09:00 | 08:30 | 592 | 25 | 50 | 50 | 6 |
| 2025-01-15, ordinary winter day | 10:00 | 09:30 | 584 | 24 | 48 | 48 | 0 |
| 2026-11-24, latest mature day | 10:00 | 09:30 | 584 | 24 | 48 | 48 | 0 |

The archive-edge probe is the first date needed by the approved study. The sampling design does not estimate an archive-wide missing rate. For each delivery date the auditor examined every native UTC key of every returned eligible publication. Selecting the greatest eligible publishTime per key selected the single release shown above across all hours on that date. All five forecast snapshots contain explicit UTC timestamps. DST changes the decision origin according to the preceding day's London offset. Both label sources reconciled exactly to local settlement-date/period aliases. [Source and feature audit](feature-audit.json)

**Why the data gate failed.** Elexon's official OpenAPI operation for /datasets/WINDFOR accepts publication-time bounds. Its native row schema, Insights.Api.Models.Responses.Generation.DatasetRows.WindGenerationForecast, lists dataset, publishTime, startTime and generation. It specifies neither duration nor coverage of the following settlement period. All 2,536 captured WINDFOR rows omit endTime. The Elexon report describes hourly forecasts. An Elexon glossary example has 49 forecast points between the two endpoints of a 48-hour span. The NETA interface describes forecast values for specified half-hour periods. Sources and versions differ, particularly across the legacy-to-Insights migration. No evidence located in the bounded review establishes that a timestamped forecast applies unchanged to both successive settlement periods throughout the study. No interpolation or half-hour replication was admitted. [Current OpenAPI](https://data.elexon.co.uk/swagger/v1/swagger.json) · [Elexon wind report](https://bmrs.elexon.co.uk/wind-generation) · [NETA definition](https://bscdocs.elexon.co.uk/bsc-module/interface-definition-documents/neta-interface-definition-and-design-document-part-1-interfaces-with-bsc-parties-and-their-agents) · [Reviewer evidence](independent-review.json)

**Target provenance.** In these files FUELHH WIND publication times equal interval end for all 240 keys. DISEBSP creation lags range from 1,330 to 87,447 seconds after interval end. Buy and sell prices agreed on every key. Ten signed values were negative. No exposed generation exceeded 50 MWh. The fixed-share adapter independently passed a constructed 61 MWh case. Source version, retrieval and immutable body/row identification are kept distinct. The price endpoint serves the latest run at request time. The sample proves neither historic price dissemination before every fit nor continuity of the wind meter population. [Price endpoint](https://bmrs.elexon.co.uk/api-documentation/endpoint/balancing/settlement/system-prices/%7BsettlementDate%7D) · [Scope, service break and rights](source-policy.json)

**Access and route.** The first direct shell HTTP probe failed DNS resolution. Browser downloads reached the official data origin, saved unmodified JSON, and carried OS-provided source URLs. Fourteen receipts use OS download times. The January-edge forecast receipt uses the first recorded local observation. No HTTP status or response headers were inferred for browser downloads. The 15 distinct requests used five publication windows, five dated WIND filters and five single-date latest-run price requests. Unconfirmed browser transfers were retried once. Relative to the initial 17:42 UTC exposure registration, all 15 stored captures fall inside five minutes. The bounded review ended within 30 minutes. [Capture ledger](source-ledger.json)

The guarded full plan has 1,363 planned request IDs over 1,059 mature days, including 152 bounded batches in each of the forecast and wind streams and 1,059 price dates. The bulk client reuses exact request IDs already stored, issues one GET at a time, bounds response size, retries at most twice, and persists a 90-minute wall deadline across restarts. Seven-day batch compatibility and achieved full-archive throughput remain untested. Elexon also documents bulk IRIS message storage. These messages would need version reconciliation to reproduce a latest-run snapshot. A different download route does not resolve interval support. The bulk command exited before issuing a market request. [Elexon's data interfaces](https://github.com/elexon-data/insights-docs/blob/main/docs/insights_data_platform.md) · [IRIS archive](https://github.com/elexon-data/insights-docs/blob/main/docs/iris_archive.md)

## What the zeroes mean

The mature calendar contains 1,059 days and 50,832 expected half-hours. For five days, the mandatory forecast interval is unqualified. The other 1,054 days were never acquired following the preflight failure. Zero is the count **admitted to the study**. Provider availability for the unacquired dates is unknown.

| Latest anchor, 24 November 2026 | Fit days / expected halves | Calibration | Validation | Blind test | Eligible in each block |
|---|---:|---:|---:|---:|---:|
| Regular 365 | 400 / 19,200 | 180 / 8,638 | 90 / 4,322 | 365 / 17,520 | 0 |
| Regular 240 | 525 / 25,198 | 180 / 8,642 | 90 / 4,320 | 240 / 11,522 | 0 |
| Descriptive pilot 90 | 765 / 36,720 | 120 / 5,758 | 60 / 2,880 | 90 / 4,322 | 0 |

The search evaluated 14 regular layouts and 21 pilot layouts. All failed. The latest mature day itself is registered as exposed. Earlier anchors also failed coverage. For each tier the search stops once every earlier anchor necessarily has insufficient fit duration. The last pilot anchor, 31 March 2025, has 162 fit days against a minimum of 180. The machine audit records every tested boundary, season numerator and denominator, longest run, gap, contamination check and rejection reason. [All attempts](coverage-audit.json) · [Freeze](freeze.json)

Contains BMRS data © Elexon Limited copyright and database right 2026.
