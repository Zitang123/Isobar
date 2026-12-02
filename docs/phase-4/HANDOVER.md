# Phase 4 CTO handover

**The held-out comparison is inconclusive.** Across all 365 eligible delivery days, the neural policy's realised utility exceeded the WINDFOR residual policy's by £874.83/day. The registered 95% paired seven-day moving-block interval was −£1,691.58 to +£3,092.18/day. Both block-length sensitivities included zero. Retain WINDFOR residual as the reference for CTO review.

These are retrospective gross cashflows for a hypothetical 1/200 share of national wind under an illustrative £70/MWh contract. The dates run from 1 November 2025 through 31 October 2026. [Held-out aggregates](test.json) · [Independent ledger replay](independent-score.json)

## Held-out policies

Values are £/delivery day except hedge and boundary share. ES averages the worst 18.25 day-equivalents of signed loss. Negative ES means the average gross cashflow in that tail was positive. The constant 50 MW rule contracts 25 MWh every half-hour, independent of the forecast shape.

| Policy | Mean gross revenue | 95% ES of loss | Utility at λ = 0.25 | Mean signed cash-out | Median hedge | Boundary share |
|---|---:|---:|---:|---:|---:|---:|
| WINDFOR residual | 96,757.97 | −27,514.38 | 103,636.56 | 80,899.99 | 0% | 71.5% |
| Neural | 97,577.44 | −27,735.79 | 104,511.39 | 87,108.17 | 0% | 85.5% |
| No contract | 97,807.98 | −24,730.28 | 103,990.54 | 97,807.98 | 0% | 100% |
| Constant 50 MW | 58,663.11 | 58,417.77 | 44,058.67 | −25,336.89 | — | — |
| Full forecast basis | 68,842.70 | −8,474.24 | 70,961.26 | −16,753.76 | 100% | 100% |

Neural minus WINDFOR mean revenue was +£819.48/day (95% interval −£1,392.28 to +£2,838.57). The loss ES difference was −£221.40/day (−£2,512.11 to +£2,807.31). Both policies usually chose a boundary hedge. The mean chosen hedge was 7.71% for neural and 16.32% for WINDFOR.

| Paired utility difference, £/day | Point estimate | Paired seven-day 95% interval |
|---|---:|---:|
| Neural minus WINDFOR, primary | +874.83 | [−1,691.58, +3,092.18] |
| Neural minus no contract | +520.85 | [−1,229.91, +2,404.90] |
| WINDFOR minus no contract | −353.98 | [−2,992.10, +2,934.07] |
| Neural minus constant | +60,452.72 | [+47,418.96, +69,997.92] |
| WINDFOR minus constant | +59,577.89 | [+47,353.70, +68,213.94] |
| Neural minus full forecast | +33,550.13 | [+24,990.15, +41,706.59] |
| WINDFOR minus full forecast | +32,675.30 | [+25,222.24, +39,825.43] |

## Acceptance

| Gate | Outcome | Evidence |
|---|---|---|
| Reviewed starting point and signatures | Pass | Both Phase 3 signatures and 189/93-member model commitments verified. All 72 inherited cases passed. [Fixture record](fixture-evidence.json) |
| Accounting and optimiser | Pass | Independent direct arithmetic checked the complete 101-point grid, exact probability mass, signed cash-out, uncapped generation, MW-to-MWh conversion, DST, flat/zero basis, boundaries and penny tie-breaking. All 81 tests passed. [Decision tests](../../tests/test_decision.py) · [Settlement tests](../../tests/test_decision_scores.py) |
| Validation workflow | Pass | 90 days, 4,320 half-hours. All 180 frozen Phase 3 path tensors exactly replayed. Independent settlement matched 450 cashflows and all three intervals. Validation neural minus WINDFOR utility was −£4,788.25/day. Its 4.5 tail-day equivalents make the tail comparison descriptive. [Validation](validation.json) · [Independent replay](validation-ledger-replay.json) |
| Test predictor and date provenance | Pass | 53 WINDFOR source receipts. All 17,520 UTC slots matched their blind commitments, with 363 normal days and both clock changes. No test outcome reads during prediction. [Predictor audit](predictor-evidence.json) |
| Decisions before targets | Pass | 730 scenario arrays committed, 221,190 hedge choices checked, 10,950 optimised and 1,095 fixed contract vectors frozen. Second predictor-only execution matched decisions, frontiers and scenario commitments byte-for-byte. [Audit](test-audit.json) · [Replay](replay-check.json) |
| Separate Phase 4 permission | Pass | Independent computational reviewer signed the code, model and data hashes, scoring rules, full mask, decisions and actual bootstrap draw commitments. Phase 3 signature rejected by the test gate. Signed permit published before the create-only reservation and target read. [Permit](permit.json) · [Signature](permit.json.sig) · [Reservation](reservation.json) |
| One historical scoring event | Pass | Isolated worker opened 53 FUELHH and 365 DISEBSP receipts and settled all registered policies on the identical calendar. 365/365 days, zero exclusions, 18.25 effective tail-day equivalents. |
| Independent outcome reproduction | Pass | 1,825 primary daily cashflows reconstructed from frozen vectors and private ledger. Maximum difference £5.83 × 10⁻¹¹ or less. Two independent ES formulations agreed. All three intervals reproduced across 6,000 paired replicates. [Evidence](independent-score.json) |
| Directional neural improvement | Inconclusive | All three registered Δutility intervals include zero. Validation and holdout have opposite point estimates. |
| Privacy and budget | Pass | Incremental spend £0. The private ledger and decision archives were read back and hash-verified. Public files contain only code, documentation, aggregates, hashes and research signatures. [Storage receipts](storage.json) |

## Sensitivities and stress

The primary utility intervals were [−£1,544.12, +£3,176.21] at three days and [−£1,672.67, +£2,967.36] at fourteen. The largest complete market week by the frozen absolute spot-cashflow measure was 20–26 October 2026. Removing it reduced the estimated primary difference to +£466.62/day over 358 days. Realised loss autocorrelation at calendar lags one and seven was 0.623 and 0.466 for neural, and 0.542 and 0.442 for WINDFOR.

The table gives neural minus WINDFOR realised utility, £/day. Only the £70, λ = 0.25 cell is the registered primary comparison. Each cell uses daily decisions frozen for those terms.

| Illustrative strike | λ = 0 | λ = 0.10 | λ = 0.25 | λ = 0.50 | λ = 1 |
|---|---:|---:|---:|---:|---:|
| £50/MWh | 0.00 | 0.00 | −6.19 | −461.77 | −66.22 |
| £70/MWh | +377.80 | +724.84 | +874.83 | +2,087.08 | +10,833.36 |
| £90/MWh | +3,174.34 | +4,022.77 | +4,584.63 | +4,646.63 | +4,888.17 |

| Historical subset | Days | Tail-day equivalents | Neural minus WINDFOR utility, £/day |
|---|---:|---:|---:|
| Any negative price | 92 | 4.60 | −3,025.12 |
| Low wind and high price in the same half-hour | 42 | 2.10 | +3,468.58 |
| Outside that joint stress | 323 | 16.15 | −169.01 |
| Worst 19 WINDFOR revenue days | 19 | 0.95 | +2,641.91 |
| Short clock-change day | 1 | 0.05 | −1,735.33 |
| Long clock-change day | 1 | 0.05 | +114,224.27 |

Stress subsets overlap. Both clock-change results describe a single day. Fit-only cutoffs were 5.341 MWh and £118/MWh. There were 428 joint-stress slots, 715 negative-price slots and 54 slots at the £70 strike. The observed basis was positive in every slot. The optimiser fixtures cover an all-zero basis and full-day price indifference. At the registered strike, actual loss strictly exceeded the daily predicted 95% VaR on 18 WINDFOR days and 7 neural days, with zero exact ties. The [full aggregates](test.json) include every fixed-rule VaR exceedance, per-policy and per-quarter measures, conditional counts and quarter-specific intervals. [Signed cash-out by price and imbalance](charts/cashout.svg)

Across £70 test origins, the median number of nondominated choices out of 101 was 65 for WINDFOR and 21 for neural. The median number of distinct donors in each model's simulated worst 5% was 11, with a median largest donor share of 18%. Both clock changes used the registered donor fallback. Across all origins, 75.17% of donor draws came from another calendar quarter. On validation, changing the simulated draw seed changed 22 WINDFOR and two neural choices in 90 days, by at most ten and six percentage points respectively. [Forecast and frontier diagnostics](forecast-verification.json)

## Scope and custody

The wind proxy and D−1 hour-start forecast come from archived national series. WINDFOR supplies both delivery half-hours at offsets 0 and 30 minutes. Generation remains uncapped. The contracted shape alone is clipped to 0–50 MWh per half-hour. Elexon's indicative prices use the latest eligible versions in the pinned research snapshot. Historical availability of that exact revision at training time remains unproved. These cashflows exclude execution costs, fees, asset-specific imbalances and operational constraints. The contract strikes are illustrative. The held-out window is consumed. Any new confirmatory hypothesis needs future data. [Qualified conventions](../phase-2s/PROTOCOL.md)

The [reproduction record](REPRODUCTION.md) gives commands and the public check. The [prejoin source and decision checkpoint](https://github.com/Zitang123/Isobar/commit/6f828f527da9bff507edfebb4ccf52337c72785d) and [signed-permit commit](https://github.com/Zitang123/Isobar/commit/8b20d1c9960bb1c608f7f374fe51077be8925a86) precede the only scoring event. The custody command took 6.384 seconds, with peak RSS of 126,812 KiB. Primary test prediction took 21.017 seconds and 0.133 GiB peak RSS. No model was refitted. Review is computational. CTO release review is pending.

**CEO Action** — None required.
