# Phase 2S · Hour-start signal study v1.2

The research question is whether an archived national wind forecast, observed at a native hour start, improves probabilistic half-hour generation and indicative imbalance-price forecasts over a seasonal baseline. The treatment of the second half-hour is an explicit modelling choice. This protocol was published before the pilot in [commit 67dfcfe](https://github.com/Zitang123/Isobar/commit/67dfcfef46d86af1399631ac8b30b8a0a9954da8). [Machine preregistration](protocol.json) · [CTO brief](../briefs/PHASE-2S-ENGINEER.md)

## Predictor and estimand

Let t be the settlement start and k its UTC hour rounded down. Select the latest native WINDFOR row with start exactly k and recorded publication no later than 10:00 London on D−1. Record the offset in minutes from k to t, the UTC delivery and native starts, the publication time, the source row fingerprint, the immutable response hash and the row index. The same selected forecast supplies inputs at offsets 0 and 30. Reject missing native keys, ambiguous latest versions, off-grid times and nonfinite or negative wind readings. Apply these rules in UTC across both London clock changes. No inference about the provider's validity interval is needed.

The generation target is a hypothetical 1/200 share of FUELHH WIND. Half-hour generation in MWh is the source's average MW divided by 400. Actual generation is uncapped. Use the latest DISEBSP indicative price from the pinned snapshot, requiring equal signed SBP and SSP. Preserve publication, creation and retrieval separately. Historical public availability of a specific revised price at the training date is unproved. Even fully qualified scores would describe a retrospective snapshot experiment.

The illustrative fixed policy offers the same contract basis B = min(50, max(0, F/400)) MWh to both halves. Set contracted MWh to C = hB, with h from 0 to 1 inclusive in steps of 0.01. Daily signed revenue is the sum of KC + P(G − C). Illustrative contract prices are £70/MWh and sensitivities £50 and £90. Use 0.95 expected shortfall of loss at risk aversion 0.25, with the inherited tie convention. The national proxy has no asset-level performance interpretation. [Inherited economics and source definitions](../phase-2r/PROTOCOL.md)

## Model and evaluation

The primary reference centres generation at the uncapped signal (F_k/400). Its fit-only empirical error pools use weekday/weekend and local half-hour, then local half-hour, then the same UTC offset. Require 30 errors at the selected level. The comparison model uses seasonal medians and empirical errors for generation and price. Price uses the same seasonal method in both models. No future outcomes, target lags or persistence input enters a projected decision. Each target has a separate calibration-block PIT map. Coupled paths retain paired donor ranks across variables and time, and require 100 eligible distinct calibration starts for the horizon.

Validate on shared complete days. Report G in MWh and P in GBP/MWh, with seven pinball quantiles, ensemble CRPS, central 50/80/90% coverage and interval width. Report combined results, both offset groups and the descriptive within-day difference between offsets. Bias is prediction minus observation. Evaluate both raw wind-signal bias and calibrated predictive-mean bias. Report joint dependence and tails independently of the marginal scores.

The v1.1 maturity guard, chronological split sizes, completeness rules, guards, seed assignments, bootstrapping and 1,000-path budget apply. Fit and calibration reject versions unavailable by their stage clocks. The privileged auditor alone has the archive. The modeller receives the approved fit, calibration and validation projections after detached signature verification under the v1.2 namespace. Blind test eligibility uses timestamps and keys. [Inherited splits](../phase-2r/PROTOCOL.md) · [New exposure register](exposures.json)

## Transport experiment

The preregistered 8–14 January 2024 pilot uses two seven-day requests and seven single-date price requests from the original 1,363-ID plan. Keep the seven new days machine-only. Time nine new immutable responses on the actual channel, including setup, retries and local capture. Multiply seconds per unique completed request by remaining exact request IDs and 1.25 for headroom. Start full acquisition only when a measured scalable route satisfies 5,400 seconds and the pilot coordinate checks pass. Historical fitting has a separate independent data and permit gate.
