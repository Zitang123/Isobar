# Phase 0 — Feasibility
Date: 29 November 2026. Status: **Phase 0 feasibility complete; conditional go for blueprint.** A production-quality training/backtest dataset is not yet qualified, and qualification is a hard Phase 2 prerequisite.

## Scope and market mechanism
GB half-hourly settlement is single-price: the published SBP equals SSP. A shortfall is a signed imbalance, not necessarily an always-positive penalty (negative prices exist). For settlement period t, let C be contracted MWh, G realised MWh, K known or illustrative contract price GBP/MWh, and P realised imbalance GBP/MWh. Ignoring fees, costs and contractual detail, revenue is R = K*C + P*(G-C). For a constant 75 MW commitment and 50 MW delivery over one half-hour, C=37.5 MWh, G=25 MWh; the shortfall is 12.5 MWh. At P=£200/MWh, imbalance cashflow is -£2,500. This is not net revenue or profit. Model a hypothetical 100 MW wind portfolio based on capacity-normalised national metered wind, not a real site; match forecast and outturn population before scaling. Retain negative prices and enforce 0 <= G <= physical capacity in MW × 0.5 hours (MWh) (investigate any breaches rather than silently clip data).

Proposed first decision: choose a next-day half-hourly contracted profile (or a scalar hedge fraction of expected generation) at a fixed D-1 cutoff after verified forecast availability. Fix an illustrative contract price as a clearly labelled assumption unless a genuine as-of executable price source is validated. Market Index Data is a short-term wholesale reference, not necessarily a known day-ahead contract quote. No live trading or claims about actual achievable returns.

## Data evidence
All sources checked 29 November 2026. Live samples via browser, not a complete dataset download.

| Source | Observed evidence | Boundary |
|---|---|---|
| [NESO historic day-ahead forecast](https://www.neso.energy/data-portal/day-ahead-wind-forecast/historic_day_ahead_wind_forecasts) | API returned 151,323 total rows in initial query; schema includes UTC delivery timestamp, local settlement date, settlement period, capacity, forecast and forecast timestamp. Dataset documented from 2018. | Do not infer coverage/availability from count. The first five 2018 records have forecast timestamp 2018-04-19 08:05:35 for delivery 2018-04-17, an explicit leakage warning. Reject late/ambiguous issues unless independently resolved. |
| [NESO publication schedule](https://www.neso.energy/data-portal/day-ahead-wind-forecast/day_ahead_wind_forecast) | Official daily publication window 09:00–09:15 UK time. | Proposed cutoff D-1 10:00 Europe/London, subject to verifying actual publication times; model issue time alone is not necessarily availability time. |
| [Elexon indicative system prices](https://bmrs.elexon.co.uk/system-prices) | Live API sample returned periods 1–48 for 2025-01-15. Includes startTime, createdDateTime, SBP and SSP. | Price is indicative, refreshed D+1, not guaranteed final. Target only; record revision and availability. |
| [Elexon generation by fuel](https://bmrs.elexon.co.uk/generation-by-fuel-type) | FUELHH live sample returned wind outturn for matching period. | National transmission metered wind excludes some embedded generation; compare scope with NESO forecast and capacity. |
| [Open-Meteo previous runs](https://open-meteo.com/en/docs/previous-runs-api) | Documentation reports most archives from January 2024, fixed lead offsets. | Optional feature enhancement, not required for baseline; verify run availability, lead offsets, offshore/grid representativeness. |
| [Open-Meteo single runs](https://open-meteo.com/en/docs/single-runs-api) | Initialisation time differs from actual publication; exact archived runs limited by model. | Choose only historically available forecasts; do not use stitched historical runs as if day-ahead. |

### Matched observed example
2025-01-15 SP1, 00:00 UTC:
- NESO forecast 7,867 MW, capacity 22,052 MW, forecast timestamp 2025-01-14 08:49:37; sample date search returned 48 rows.
- Elexon wind outturn 6,462 MW; publishTime 2025-01-15 00:30 UTC.
- Elexon indicative SBP = SSP = £77/MWh; createdDateTime 2025-01-16 00:44:43 UTC.
- Arithmetic wind forecast error (actual minus forecast) = -1,405 MW; matching scope still requires wider verification.

Reproduction endpoints:
- https://api.neso.energy/api/3/action/datastore_search?resource_id=7524ec65-f782-4258-aaf8-5b926c17b966&limit=5
- https://api.neso.energy/api/3/action/datastore_search?resource_id=7524ec65-f782-4258-aaf8-5b926c17b966&filters=%7B%22Date%22%3A%222025-01-15%22%7D&limit=3
- https://data.elexon.co.uk/bmrs/api/v1/balancing/settlement/system-prices/2025-01-15
- https://data.elexon.co.uk/bmrs/api/v1/datasets/FUELHH?settlementDateFrom=2025-01-15&settlementDateTo=2025-01-15&settlementPeriod=1&fuelType=WIND

## Licences and cost
Elexon public API documentation says no API key required ([developer portal](https://developer.data.elexon.co.uk/)). Check each dataset's coverage under the [BSC Open Data Licence](https://www.elexon.co.uk/bsc/data/open-data-requests/bsc-open-data-licence/) and attribute as required. NESO dataset page identifies NESO Open Data Licence; check exact terms before redistribution. Open-Meteo free hosted API is non-commercial with attribution; commercial usage is not assumed free. Keep raw data out of Git until terms are confirmed; publish acquisition scripts, provenance, hashes and permitted samples only.

## Required gate before modelling
1. Acquire bounded date samples including DST transitions and difficult prices; validate then expand to candidate 2024-2026 common period (actual range determined by evidence).
2. Audit coverage, uniqueness, missingness, revisions, timezone, local settlement identifiers (46/48/50 periods), actual/forecast population, physical bounds and issue/availability timestamps. Create a frozen split manifest before fitting.
3. Explicitly verify as-of cutoff or exclude uncertain features. No random train/test split.
4. Qualify the hypothetical price contract assumptions and financial calculations, including negative prices and zero imbalance cashflow under perfect delivery.
5. Use conventional baselines first; neural benefit is a hypothesis, not an acceptance criterion.

## Verdict
The public evidence and matching sample support a conditional green light. The strongest immediate threat is leakage and mismatched metering, not lack of neural architecture. No training, backtesting or commercial viability has been established.
