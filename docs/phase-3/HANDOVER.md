# Phase 3 validation handover

**Retain WINDFOR residual as the generation reference.** The fixed neural candidate increased generation CRPS by 0.930 MWh per half-hour and price CRPS by £3.596/MWh relative to WINDFOR on the same 90 validation days. Paired seven-calendar-day bootstrap 95% intervals were [0.540, 1.402] and [2.607, 4.575], respectively. Lower scores are better. Its nominal 90% generation interval covered 63.24% of outcomes. The independent reproduction returned the same weights, calibration and scores. No candidate was promoted.

The January qualification workstream ran on 2 December 2026. The CEO extended this session through Phase 3. An independent computational reviewer signed separate entry permits for the conventional and neural experiments. The CTO retains the release decision. [Data qualification and conventional handover](../january-qualification/2026-12-02/HANDOVER.md) · [Independent entry review](ENTRY-REVIEW.md)

## Acceptance

| Gate | Result | Evidence |
|---|---|---|
| Fresh direct HTTP and archive within 90 minutes | Pass | Nine HTTP 200s, zero retries, 2.629951 seconds. The 1,349 outstanding requests projected to 492.750542 seconds with headroom. Bulk command completed in 449.577 seconds. All 1,363 request IDs reopened. |
| Coverage, chronology and provenance | Pass for retrospective validation | 50,832/50,832 half-hours across 1,059 days. All six London clock changes reconciled. The signed common split contains 376 fit, 180 calibration, 90 validation and 365 sealed test days. |
| Real conventional baselines and independent reproduction | Pass | 189 numerical output files matched byte-for-byte across distinct isolated machines. Both energy baselines triggered the prespecified 90% coverage warning. |
| Own-trained neural comparator | Pass for execution | One registered 2×32 tanh network, 20 fixed Adam epochs, fit-only feature and price scaling. An uncapped hurdle-lognormal models wind energy. A signed Student-t with four degrees of freedom models price. No model search or synthetic augmentation. |
| Calibration, scenarios and real validation | Pass for execution | Two target-specific calibration maps, 179 eligible exact 48-slot donors, 1,000 paired daily paths at each of 90 origins per model. Both offsets received 2,160 validation periods. |
| Independent neural verification | Pass | Reopened all 93 numerical artifacts in both runs. Reconstructed 672 quantiles and 96 values of one bivariate path from weights and independently recovered donor ranks. All 18 aggregate score checks passed. |
| Neural improvement | Failed | Both primary paired CRPS differences favoured WINDFOR. Neural also had the highest combined joint energy score and the lowest wind interval coverage. |
| Resource, privacy and scope | Pass | Primary neural fit took 0.876 seconds and the whole command 22.326 seconds. Peak RSS was 0.150 GiB or less. Both workers used one numerical thread. Provider bodies, model inputs, weights and individual paths remain private. No final test scoring. Incremental cost £0. |

## Scores

Validation covers 26 July through 23 October 2025. G is MWh per half-hour and P is GBP/MWh. Each pinball entry averages the seven registered quantile losses. Each day has equal weight. The 50%, 80% and 90% columns report the observed fraction within the central predictive interval.

| Target | Model | Offset | Periods | Mean pinball | CRPS | 50% coverage | 80% coverage | 90% coverage |
|---|---|---|---:|---:|---:|---:|---:|---:|
| G | WINDFOR residual | Combined | 4320 | 1.0545 | 2.6004 | 41.67% | 74.54% | 84.44% |
| G | WINDFOR residual | :00 | 2160 | 1.0450 | 2.5762 | 41.85% | 74.35% | 84.44% |
| G | WINDFOR residual | :30 | 2160 | 1.0640 | 2.6245 | 41.48% | 74.72% | 84.44% |
| G | Seasonal | Combined | 4320 | 2.4052 | 6.1349 | 46.32% | 72.22% | 83.22% |
| G | Seasonal | :00 | 2160 | 2.4033 | 6.1305 | 46.11% | 72.36% | 83.38% |
| G | Seasonal | :30 | 2160 | 2.4071 | 6.1392 | 46.53% | 72.08% | 83.06% |
| G | Neural | Combined | 4320 | 1.4966 | 3.5306 | 31.23% | 50.72% | 63.24% |
| G | Neural | :00 | 2160 | 1.6371 | 3.8893 | 27.64% | 49.72% | 61.94% |
| G | Neural | :30 | 2160 | 1.3561 | 3.1718 | 34.81% | 51.71% | 64.54% |
| P | WINDFOR residual | Combined | 4320 | 9.3230 | 23.1900 | 54.21% | 84.03% | 92.01% |
| P | WINDFOR residual | :00 | 2160 | 9.4120 | 23.4127 | 53.33% | 83.66% | 91.67% |
| P | WINDFOR residual | :30 | 2160 | 9.2340 | 22.9673 | 55.09% | 84.40% | 92.36% |
| P | Seasonal | Combined | 4320 | 9.3230 | 23.1899 | 54.21% | 84.03% | 92.01% |
| P | Seasonal | :00 | 2160 | 9.4120 | 23.4126 | 53.33% | 83.66% | 91.67% |
| P | Seasonal | :30 | 2160 | 9.2340 | 22.9673 | 55.09% | 84.40% | 92.36% |
| P | Neural | Combined | 4320 | 10.6296 | 26.7863 | 51.50% | 83.38% | 93.17% |
| P | Neural | :00 | 2160 | 10.6361 | 26.7912 | 51.11% | 82.73% | 92.08% |
| P | Neural | :30 | 2160 | 10.6230 | 26.7813 | 51.90% | 84.03% | 94.26% |

## Joint scenarios

The joint tail is the combination of low generation and high price using thresholds estimated only on fit days. The observed count was 130 of 4,320 intervals. All three models understated the magnitude of the contemporaneous negative rank correlation. Neural underestimated the persistence of wind generation from one half-hour to the next. Its mean scenario lag-one correlation was 0.544, compared with 0.967 observed. Scenario diagnostics and the alternate seed are available in the [neural metrics](validation.json) and [baseline metrics](../january-qualification/2026-12-02/baseline-validation.json).

| Model | Offset | Joint energy score | Observed joint tail | Simulated joint tail | Observed rank correlation | Simulated rank correlation |
|---|---|---:|---:|---:|---:|---:|
| WINDFOR residual | Combined | 0.27485 | 3.01% | 3.99% | -0.197 | -0.061 |
| WINDFOR residual | :00 | 0.27466 | 3.19% | 3.90% | -0.197 | -0.056 |
| WINDFOR residual | :30 | 0.27332 | 2.82% | 4.08% | -0.195 | -0.064 |
| Seasonal | Combined | 0.29073 | 3.01% | 2.05% | -0.197 | -0.172 |
| Seasonal | :00 | 0.29061 | 3.19% | 2.07% | -0.197 | -0.165 |
| Seasonal | :30 | 0.28925 | 2.82% | 2.04% | -0.195 | -0.179 |
| Neural | Combined | 0.30690 | 3.01% | 3.74% | -0.197 | -0.055 |
| Neural | :00 | 0.30733 | 3.19% | 4.32% | -0.197 | -0.066 |
| Neural | :30 | 0.30544 | 2.82% | 3.15% | -0.195 | -0.046 |

## Reproduction

The [registered experiment and prerequisite commit](https://github.com/Zitang123/Isobar/commit/d59514c9747a4e152e4dc52ed61f1de59628343a) predates the [frozen implementation](https://github.com/Zitang123/Isobar/commit/c9280898596325f9e8ff7dd94ecf18c8a97714fe). Both historical fits began after the independent Ed25519 entry signature, source freeze and fixture checks passed. Fixture evaluation found and corrected floating-point cancellation in the hurdle CDF and inverse-tail calculation before fitting. Each isolated machine passed all 72 tests. The source bundle contains 31 hashed inputs.

From the repository root, the first command verifies public commitments and signatures without market data. The remaining commands describe the executed private workers. Each needs only the three approved projections, the signed permit and that worker's conventional validation directory at the paths below. The workspaces had CPython 3.13.18, NumPy 2.3.4, SciPy 1.17.1 and OpenSSH for signature verification.

~~~sh
python3 docs/phase-3/verify.py
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python docs/phase-3/run_validation.py --bundle /vercel/model-inputs --baseline /vercel/model-results/primary --output /vercel/model-results/neural --prefit-sha256 a09bc678c1987b72e2455f5289a3bfbad1120cdb6908c80deeedc0e9a80ab138
# On the separate reproduction worker
.venv/bin/python docs/phase-3/run_validation.py --bundle /vercel/model-inputs --baseline /vercel/model-results/replay --output /vercel/model-results/neural --prefit-sha256 a09bc678c1987b72e2455f5289a3bfbad1120cdb6908c80deeedc0e9a80ab138
.venv/bin/python docs/phase-3/review_results.py --bundle /vercel/model-inputs --output /vercel/model-results/neural
~~~

| SHA-256 commitment | Digest |
|---|---|
| Complete raw manifest | d8113b018cf1539463908691493004a7ec1f40eda8ccbefc4dff1bf2a18db1eb |
| Conventional signed permit | 9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87 |
| Neural signed entry | e531bb13daafadd74d76dafb62aad72fdbf323940eed9baef6261df7d2ce2bda |
| Neural pre-fit manifest | a09bc678c1987b72e2455f5289a3bfbad1120cdb6908c80deeedc0e9a80ab138 |
| Fitted weights, feature and price transforms, and fit loss history | dd3c600cda7f3c98b23da3818d939d213c9e86ecadc4af07fcf49c31dbaf81e5 |
| Neural calibration | 44a7457c3b614782dcac4bc390d157c0db3948acfd0909a0bd74d305b45ae142 |
| Neural validation report | 67c7976ed7f408b32bb6137a80513fa63d4cb52f7ed4e19311c55ac66d3fde34 |

The [two-run ledger and private storage commitments](run.json) record the separately reopened archive, fit bundle and numerical outputs. The [independent numerical audit](verification.json) reports exactly which values were recomputed.

## Scope of the result

Generation represents a hypothetical 1/200 share of national transmission-metered wind. The price target is a frozen indicative imbalance price. Creation time is observed, while historical first dissemination and subsequent revision behaviour remain uncertain. Validation covers a summer and autumn window. The results do not establish full-year or site-level performance, achievable revenue or commercial readiness. The 365-day test remains sealed for a later authorised decision.

Contains BMRS data © Elexon Limited copyright and database right 2026.

**CEO Action** — None required.
