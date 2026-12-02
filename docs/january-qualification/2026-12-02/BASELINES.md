# Conventional validation on the qualified January archive

The hour-start WINDFOR model reduced the generation CRPS by 3.534 MWh across 90 validation days. The paired seven-day block interval for WINDFOR minus seasonal was −4.558 to −2.539 MWh. Both models undercovered generation at the nominal 90% level. The two models share a seasonal price component and achieved nearly identical price scores.

## Marginal scores

Pinball averages the seven registered quantile losses. Each summary first averages periods within a day and then gives the 90 days equal weight. G scores are MWh per half-hour. P scores are GBP/MWh. Three coverage columns give the percentage of validation outcomes inside each central interval.

| Target | Model | Delivery | Periods | Pinball | CRPS | 50% coverage | 80% coverage | 90% coverage |
|---|---|---|---:|---:|---:|---:|---:|---:|
| G | WINDFOR residual | Combined | 4,320 | 1.0545 | 2.6004 | 41.67% | 74.54% | 84.44% |
| G | WINDFOR residual | :00 | 2,160 | 1.0450 | 2.5762 | 41.85% | 74.35% | 84.44% |
| G | WINDFOR residual | :30 | 2,160 | 1.0640 | 2.6245 | 41.48% | 74.72% | 84.44% |
| G | Seasonal | Combined | 4,320 | 2.4052 | 6.1349 | 46.32% | 72.22% | 83.22% |
| G | Seasonal | :00 | 2,160 | 2.4033 | 6.1305 | 46.11% | 72.36% | 83.38% |
| G | Seasonal | :30 | 2,160 | 2.4071 | 6.1392 | 46.53% | 72.08% | 83.06% |
| P | WINDFOR residual | Combined | 4,320 | 9.3230 | 23.1900 | 54.21% | 84.03% | 92.01% |
| P | WINDFOR residual | :00 | 2,160 | 9.4120 | 23.4127 | 53.33% | 83.66% | 91.67% |
| P | WINDFOR residual | :30 | 2,160 | 9.2340 | 22.9673 | 55.09% | 84.40% | 92.36% |
| P | Seasonal | Combined | 4,320 | 9.3230 | 23.1899 | 54.21% | 84.03% | 92.01% |
| P | Seasonal | :00 | 2,160 | 9.4120 | 23.4126 | 53.33% | 83.66% | 91.67% |
| P | Seasonal | :30 | 2,160 | 9.2340 | 22.9673 | 55.09% | 84.40% | 92.36% |

The raw WINDFOR signal exceeded realised generation by 3.376 MWh on average. The calibrated residual model reduced that bias to +0.645 MWh. Its 90% interval covered 84.44% of observations at each offset, which triggers the registered five-percentage-point warning. The seasonal model also triggered it. The machine report includes interval widths, PIT bins, seven quantile-specific losses, offset differences and paired 3-, 7- and 14-day block analyses. [Full validation metrics](baseline-validation.json)

## Joint scenarios

Both models drew 1,000 paired generation and price paths per validation date using 179 distinct eligible 48-period calibration donors. Generation and price tail cutoffs were the fit-only 10th and 90th percentiles. The energy score scales generation by 50 MWh and prices by their fit-only standard deviation. Lower scores indicate closer joint forecasts by that measure.

| Model | Delivery | Energy score | Observed joint tail | Simulated joint tail | Observed G/P rank correlation | Simulated G/P rank correlation |
|---|---|---:|---:|---:|---:|---:|
| WINDFOR residual | Combined | 0.27485 | 3.01% | 3.99% | -0.197 | -0.061 |
| WINDFOR residual | :00 | 0.27466 | 3.19% | 3.90% | -0.197 | -0.056 |
| WINDFOR residual | :30 | 0.27332 | 2.82% | 4.08% | -0.195 | -0.064 |
| Seasonal | Combined | 0.29073 | 3.01% | 2.05% | -0.197 | -0.172 |
| Seasonal | :00 | 0.29061 | 3.19% | 2.07% | -0.197 | -0.165 |
| Seasonal | :30 | 0.28925 | 2.82% | 2.04% | -0.195 | -0.179 |

The residual model produced the lower energy score. The seasonal model more closely matched the observed contemporaneous wind–price rank correlation. The low-wind/high-price event occurred in 130 of 4,320 periods. The residual model overpredicted its frequency and the seasonal model underpredicted it. The report includes lagged dependence, co-exceedance counts and the alternative donor seed. On each offset grid, a one-step lag is one hour. On the combined grid, it is 30 minutes.

## Execution and interpretation

The 376 fit days, 180 calibration days and 90 validation days are disjoint. The modeller received the three approved projections and the signed permit. The independent audit kept the 365-day final test sealed. Reopening 189 private artifact hashes and recomputing every pinball, CRPS and coverage score across 8,640 model-periods passed. An additional check rebuilt the seven primary marginal quantiles at the first delivery period and one complete bivariate path per model from donor ranks. [Fit permit](fit-permit.json) · [Worker isolation](modeller-isolation.json) · [Measured execution and commands](baseline-run.json)

These results describe a retrospective national proxy using the 1/200 share of metered FUELHH wind and the snapshot of indicative DISEBSP prices. Historical availability of subsequently revised target versions is unproved. The 90 validation days span 26 July through 23 October 2025. They do not cover winter delivery or either clock change. The scores establish neither full-year performance nor achievable contracts or profits.

Contains BMRS data © Elexon Limited copyright and database right 2026.
