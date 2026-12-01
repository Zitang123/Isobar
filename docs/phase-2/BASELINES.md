# Reference models and joint scenarios

**Historical status: unscored.** The historical run produced zero trained references, calibration maps, donor banks, forecasts, paths or validation scores. Phase 2 uses the prespecified official-plus-residual control. The other two references provide context. No ranking, utility, profit, risk reduction or neural result follows from the software tests.

| Implemented control | Centre used at each origin | Empirical error law |
|---|---|---|
| Persistence | Most recent prior, released matching local half-hour within 14 days, with the specified autumn-fold preference | Fit-block historical errors against those origin-safe lag values |
| Seasonal | Fit-only median by local half-hour and weekday/weekend | Deviations from earlier, mature empirical centres while constructing fit errors |
| Official plus residual | Scaled public wind forecast for energy, seasonal centre for indicative price | Separate fit-only forecast and seasonal price errors |

Minimum cell support is 30. Backoff proceeds from weekday/weekend × half-hour to half-hour to the complete fit pool. Record the selected level. The baseline energy law censors forecast support to [0,50] MWh. Raw input or outcome bound breaches reject the observation. Signed prices retain empirical support. Calibration uses a separate block, randomized PIT in CDF jumps, endpoint anchors and midrank knots. Each model carries its own calibration PIT bank. Common donor draws and a single replica tie order preserve the paired temporal ranks. Each forecast outputs [1000,H,2] and equal weights. Fewer than 100 unique valid donors rejects a horizon. The 46/50-slot fallback uses continuous UTC windows beginning at calibration local midnight. No gap is stitched.

The private validation writer records fit and calibration arrays, donor dates and fallback flags per horizon, weighted paths, PITs, quantiles and metrics. The summary keeps pinball/CRPS and width/coverage in their original units, equal-day weighting, paired block intervals, energy score and tail-event counts. Historical co-exceedances, coverage warnings, dependence errors, DST skill and real calibration quality all remain unmeasured.

**Executed numerical rehearsal.** Two final runs used the same invented trajectory generator and real settlement clocks. Each supplied 365 fit, 180 calibration and 90 validation days, with 4,320 validation intervals per control. Each generated 1,000 joint paths per model and origin for each of two seeds, and hashed 289 temporary private artifacts. Tests separately exercised both DST lengths. The historical interval denominator in the latest failed layout was 4,322. These counts refer to different calendars.

Independent algorithms checked an empirical energy quartile from training residuals, reconstructed a complete sampled paired path using scalar ranks, and compared price pinball and sorted-ensemble CRPS against direct formulas. The final fixture also verifies each input lag value against its earlier generated observation and release deadline. The official model, calibration and aggregate score hashes matched on both duration runs. Reported fixture hashes are reproducibility fingerprints. The temporary arrays were discarded.

| Two synthetic passes | First | Repeat |
|---|---:|---:|
| Model fit | 0.373 s | 0.368 s |
| Fit, calibration, paths and validation writer | 13.144 s | 13.722 s |
| Process peak RSS | 0.134 GiB | 0.131 GiB |
| Configured numerical threads | 1 | 1 |

[Runtime and checksums](run-ledger.json) · [Numerical fixtures](../../tests/test_references.py) · [Forecasts](../../src/isobar/references.py) · [Calibration and scenarios](../../src/isobar/scenarios.py) · [Diagnostics](../../src/isobar/diagnostics.py)
