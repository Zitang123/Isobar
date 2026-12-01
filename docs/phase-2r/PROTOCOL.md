# Retrospective snapshot study v1.1

Can the decision-time WINDFOR signal improve forecasts of the later FUELHH wind aggregate over a calendar-based reference on the same GB delivery days? The second target is signed indicative imbalance price. This amendment was fixed before any historical fit. [Machine specification](protocol.json) · [CTO brief](../briefs/PHASE-2R-ENGINEER.md)

| Study property | Original v1.0 | Successor v1.1 |
|---|---|---|
| Generation estimand | 100 MW proxy scaled by compatible national capacity and meter population | Hypothetical 1/200 share of FUELHH WIND. Meter membership can change. |
| Predictor | Matched capacity and wind forecast released by decision time | Latest archived WINDFOR at each native timestamp. Population equality is unnecessary. |
| Labels | Demonstrated historical publication and revisions by D+7 noon | Exact FUELHH publication and latest available DISEBSP run at acquisition. D+7 noon guards maturity only. |
| Training availability | Historical public availability had to be proved | Require timestamps by fit/calibration stage. Retrospective creation can precede public dissemination and subsequent revisions can affect labels and eligibility. |

## Quantities and timing

At 10:00 Europe/London on the preceding day, select the latest published WINDFOR MW reading for each delivery hour. Resolve local midnight boundaries to UTC before matching. Days have 23, 24 or 25 native hours and 46, 48 or 50 settlement periods. Require source evidence that an hourly forecast applies to both consecutive half-hours. Missing releases, ambiguous winning revisions and invalid observations exclude the key. A defective winning label cannot fall back to an earlier version.

For half-hour average national wind power A in MW, G=A/400 MWh. The forecast centre is F/400. Contract basis B=min(50,max(0,F/400)) MWh. Require finite nonnegative wind MW. Illustrative fixture input 24,400 MW yields 61 MWh of generation. Only the contract basis has the 50 MWh limit. Require equal system buy and sell prices, including negative values, in GBP/MWh.

Set h from 0 to 1 inclusive, in steps of .01. C=hB and daily revenue R is the sum of K C + P(G−C) in GBP. K=£70/MWh, with £50 and £90 sensitivities. Maximise expected revenue less 0.25 times upper 5% expected shortfall of loss −R, with fractional mass at the tail boundary. Pick the smallest h within £0.01/day of the maximum. The economics describe an illustrative exposure.

## Chronology and permission to fit

Candidate calendar 1 January 2024 through 29 November 2026. Starting at the last mature day, step backwards to prior month ends. At each regular anchor try 365 then 240 test days, following at least 365 fit days, 180 calibration days and 90 validation days. Insert eight whole guard days between roles. Only after exhausting regular layouts for coverage or duration may the descriptive 180/120/60/90 layout be tried. Require at least 180 consecutive complete test days in regular layouts and 60 in the pilot. Maximum consecutive ineligible test days is three. Every block requires 95% complete days and slots, plus 90% complete days in each season represented by at least 14 days. Use the same complete days for both models and zero registered exposure in test. Both fallbacks support descriptive inference only.

A privileged auditor verifies raw hashes, source semantics, known versions, maturity, stage cutoffs, masks and documented anomalies. Fit versions must be known by the first scheduled calibration origin and calibration versions by the first scheduled validation origin. Validation and blind test eligibility use the frozen snapshot. Reject unknown timestamps. Keep test targets in the auditor vault. Only eligibility flags and version clocks enter the split search. A positive permit requires a detached OpenSSH signature from an independently trusted reviewer. The worker receives a pinned permit digest and only three authenticated modelling projections. Even a successful comparison with this acquisition policy is a retrospective snapshot experiment. [Exposure registry](exposures.json)

## Baselines, dependence and scores

The primary model adds fit-only empirical wind residuals to the uncapped WINDFOR energy signal and fit-only empirical price residuals to its seasonal median. The second model uses seasonal medians and residuals for both outputs. Estimate seasonal training errors against centres from observations whose known version times precede the training origin. Use the local half-hour and weekday/weekend cells with the original 30-sample backoff. Censor negative generated energy at zero. Keep signed prices. Persistence requires a separately time-qualified prior signal. This projection supplies none. Outcome lags are excluded from all decision features.

Estimate empirical PIT maps on calibration data alone, randomising ties and anchoring endpoints. Form 1,000 paired paths by applying calibration trajectory ranks to calibrated quantiles. Require 100 distinct eligible donor starts. Prefer exact day length, otherwise flag contiguous H-slot UTC windows from calibration midnights, wholly inside calibration. Save donor dates, draw indices and seeds privately.

Score both marginals separately with pinball and ensemble CRPS in MWh and GBP/MWh. Report 50%, 80% and 90% coverage and interval widths, joint energy score, temporal and cross-variable dependence, and coincident low-energy/high-price frequencies. Joint score distance uses 50 MWh as a fixed unit scale and fit-only price standard deviation. Paired seven-day calendar blocks retain gaps and yield 95% intervals from 2,000 draws. Log sparse and undefined strata. Fixed seeds and thresholds are registered in the machine specification.

## Later neural comparator

Two 32-unit tanh layers with train-only standardisation. The energy head puts probability pi=sigmoid(a) at zero. Positive generation follows a lognormal with log-location mu and log-scale parameter sigma=0.01+softplus(b) for the underlying normal distribution. Use negative log mass at zero and negative log positive mixture density otherwise, including the lognormal Jacobian. For u above pi use the positive-component quantile at (u−pi)/(1−pi). For u at or below pi return zero. Signed standardised price follows a location-scale Student-t with four degrees of freedom and scale 0.01+softplus(c). Invert its CDF and undo training standardisation. Weight target NLLs equally, average slots within a day, then average days. Use seed 1729, Adam at 0.001, 32-day batches, 20 epochs and zero tuning trials. Only archived wind forecasts and deterministic calendar/horizon features are eligible. This is a design for later review.
