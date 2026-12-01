# Phase 0 independent recheck · 1 December 2026

**Verdict.** The four bounded provider queries support designing a historical GB national wind proxy. Phase 0's matched values and late-issue warning reproduced. The matching timestamps establish a join key. They leave the forecast's historical public release time and the identity of the underlying meter populations open.

## Observations from provider JSON

Capture time 2026-12-01 16:37:08 UTC. The machine-readable [ledger](checks/source-ledger.json) includes the four exact URLs, capture instants, complete displayed JSON lengths and SHA-256 hashes before parsing. Direct API pages opened in a browser. Session verification compared the decoded values and hashed the original displayed JSON text. These are representation hashes. HTTP headers, compression, byte-order marks and trailing wire whitespace were unavailable. The Phase 2 manifest must hash downloaded payload bytes before transformation. No full source payloads are published here.

| Query | Observed delivery, fields and units | Comparison with [Phase 0](../PHASE-0.md) |
|---|---|---|
| [NESO wind, dated query](https://api.neso.energy/api/3/action/datastore_search?resource_id=7524ec65-f782-4258-aaf8-5b926c17b966&filters=%7B%22Date%22%3A%222025-01-15%22%7D&limit=3) | 3 returned, total 48. Record 118317 has `Datetime_GMT=2025-01-15T00:00:00`, `Date=2025-01-15`, `Settlement_period=1`, `Capacity=22052` MW, `Incentive_forecast=7867` MW, `Forecast_Timestamp=2025-01-14T08:49:37`. Raw time strings have no offset. Schema identifies delivery as UTC and gives a Z-suffixed example for forecast creation. | Exact published fields match. At this January date UK civil time is UTC. Issue precedes the proposed 10:00 cutoff by 70 min 23 s. Historical release remains unproved. |
| [Elexon FUELHH, WIND, SP1](https://data.elexon.co.uk/bmrs/api/v1/datasets/FUELHH?settlementDateFrom=2025-01-15&settlementDateTo=2025-01-15&settlementPeriod=1&fuelType=WIND) | 1 returned. `startTime=2025-01-15T00:00:00Z`, same date and period, `generation=6462` average MW, `publishTime=2025-01-15T00:30:00Z`. | Exact match. Observed after the decision. Raw difference actual minus forecast = −1,405 MW. Interpretation as a population-matched forecast error requires the scope audit. |
| [Elexon indicative system prices](https://data.elexon.co.uk/bmrs/api/v1/balancing/settlement/system-prices/2025-01-15) | 48 ordered periods 1–48, SBP=SSP in each. DISEBSP SP1 starts 00:00Z, same date and period, both £77/MWh. `createdDateTime=2025-01-16T00:44:43Z`. | Exact match, including vintage timestamp. This revised indicative response supplies a historical outcome. Creation differs from the timestamp of the earliest public indicative price. |
| [NESO unfiltered limit 5](https://api.neso.energy/api/3/action/datastore_search?resource_id=7524ec65-f782-4258-aaf8-5b926c17b966&limit=5) | Records 1–5, local date 17 Apr 2018, SP1–5, UTC starts 16 Apr 23:00 through 17 Apr 01:00. All five have issue 19 Apr 08:05:35. API returned total 151,419. | The five late issues reproduce even allowing a one-hour timezone uncertainty. Exclude all five from decision inputs. Total rose by 96 since 29 Nov (151,323). Counts alone cannot distinguish appended rows, revisions or completeness. |

### Provider documentation and rights

| Source | Independently checked | Consequence |
|---|---|---|
| NESO metered wind | Daily advertised 09:00–09:15 clock-time publication. Historic resource defines delivery, issue, MW and transmission capacity. Dataset metadata assigns the NESO Open Data Licence. [Publication](https://www.neso.energy/data-portal/day-ahead-wind-forecast/day_ahead_wind_forecast) · [historic schema](https://www.neso.energy/data-portal/day-ahead-wind-forecast/historic_day_ahead_wind_forecasts) · [rights](https://www.neso.energy/data-portal/day-ahead-wind-forecast) | Schedule is a target. Require per-vintage independently timestamped availability or a documented conservative version-specific bound. **Supported by National Energy SO Open Data.** [Licence v1.0](https://www.neso.energy/data-portal/neso-open-licence) |
| GB cash-out and price vintage | Elexon documents equal buy/sell price per half-hour, indicative first calculation, subsequent D+1 refresh and distinct final prices. Market Index Price represents short-term wholesale trades. [Settlement](https://www.elexon.co.uk/bsc/settlement/imbalance-pricing/) · [indicative report](https://bmrs.elexon.co.uk/system-prices) | Evaluate a declared indicative price vintage only. Quote K is an assumption. The D+1 calculation cannot supply an earlier trading input. |
| Metering | FUELHH is average MW from operational transmission metering. Some embedded renewable production is outside coverage and fuel mapping is tied to BM units. [Glossary](https://www.elexon.co.uk/bsc/glossary/half-hourly-generation-by-fuel-type/) · [report](https://bmrs.elexon.co.uk/generation-by-fuel-type) | Match effective-dated BMU populations and capacity conventions. Correlation between totals cannot establish common membership. |
| Elexon access and attribution | Public endpoint access needs no API key. The developer portal explicitly directs API users to BMRS Data Licence Terms. Phase 0 identified the general BSC Open Data Licence. The BMRS-specific terms govern non-BSC-party reuse of covered Insights data and exclude unauthorised third-party rights. [API portal](https://developer.data.elexon.co.uk/) · [BMRS terms](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/) · [general BSC terms](https://www.elexon.co.uk/bsc/data/open-data-requests/bsc-open-data-licence/) | **Contains BMRS data © Elexon Limited copyright and database right 2026.** Preserve attribution, including in exports. Check underlying-party rights and notices before releasing raw or derived artifacts at scale. |
| Optional weather | Open-Meteo offers rate-limited noncommercial hosted access and requires attribution. Fixed previous-run offsets differ from actual publication. Single-run archive lists ECMWF IFS from March 2024, most other models from April 2026. [Pricing](https://open-meteo.com/en/pricing) · [previous runs](https://open-meteo.com/en/docs/previous-runs-api) · [single runs](https://open-meteo.com/en/docs/single-runs-api) | No weather data were queried. Weather is outside the required V1 feature set. Any future run needs geographic coverage, archived issue and demonstrable dissemination by cutoff. |

## Independent arithmetic · illustrative contracts

In a 30-minute period, average MW times 0.5 gives MWh. For this fixture K=£70/MWh, physical cap 100 MW. The cash column is P(G−C), total is KC+cash. Operating costs and fees are outside scope.

| Commitment / output (MW) | P (£/MWh) | C / G (MWh) | G−C (MWh) | Imbalance cash (£) | Total revenue (£) |
|---|---:|---|---:|---:|---:|
| 75 / 50 | 200 | 37.5 / 25 | −12.5 | −2,500 | 125 |
| 50 / 75 | 200 | 25 / 37.5 | 12.5 | 2,500 | 4,250 |
| 75 / 75 | 200 | 37.5 / 37.5 | 0 | 0 | 2,625 |
| 75 / 50 | −40 | 37.5 / 25 | −12.5 | 500 | 3,125 |
| 50 / 75 | −40 | 25 / 37.5 | 12.5 | −500 | 1,250 |
| 0 / 100 | 0 | 0 / 50 | 50 | 0 | 0 |
| 100 / 0 | 200 | 50 / 0 | −50 | −10,000 | −6,500 |

The 75/50 deficit costs £2,500 in imbalance cash alone. When the price is negative, a deficit generates a positive imbalance cashflow. Each boundary breach (−1 or 101 MW, on either side) was rejected by the independent arithmetic checker. The bound is 50 MWh per period.

## Reproduction and qualification

Run `python3 docs/blueprint/checks/check_math.py` offline. To repeat the four bounded queries from a network-connected machine, run `python3 docs/blueprint/checks/recheck_samples.py`. It prints retrieval UTC, received-body hashes, counts, fields and any changes. Use `--from-dir DIR` for four privately stored original JSON bodies named after the ledger IDs. It writes no files. A changed hash warrants a field/vintage comparison. Do not replace previously dated evidence. In this session the search gateway could not open parameterised endpoints, the browser displayed all four, and the independent command-line transport reported DNS failure. Browser parsing independently returned four matches. A second Python replay of the four captured JSON texts also returned four MATCH results with all four ledger hashes reproduced. An initial private export failed decompression; the replacement was checked byte for byte against the browser hashes before use. Official documentation was checked on 1 December 2026.

Before fitting, prove forecast availability by the candidate cutoff, revision history of predictor lags, compatible national coverage and denominator, adequate contiguous qualified history, rights for each artifact and the frozen evaluation mask. The quote remains illustrative. Elexon WINDFOR offers a candidate cross-check with publication times, but multiple releases and different forecast definitions require exact version and population matching. [Wind forecast documentation](https://bmrs.elexon.co.uk/api-documentation/endpoint/forecast/generation/wind/latest)
