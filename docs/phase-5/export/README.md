# Replay data contract

The catalogue identifies one immutable Phase 4 research run. The portable review bundle includes four delivery dates out of the 365-day common calendar. The default case is 1 November 2025. The independent review date is 19 January 2026. The two London clock changes fall on 29 March and 25 October 2026. The same historical metrics accompany every case.

From the data root, `release.json` pins the SHA-256 of `v1/manifest.json`. The catalogue points to a hashed run index under `v1/runs/<run_id>/index.json`. Its descriptors give relative paths, SHA-256 and lengths in bytes for the day objects, `metrics.json` and `evidence/<hash>.json`. All hashes cover exact UTF-8 file bytes. The approved release commitment must be obtained independently of an untrusted replacement data root. [Reader types](contract.d.ts) · [Machine verification](verification.json)

### Sources and interpretation

The exporter verifies the research permit, frozen predictor/decision files, frozen model map, parameter/calibration hashes and each regenerated scenario commitment. It opens the registered forecast-only projection and frozen decision summaries. It restores WINDFOR residual calibration and generates the previously committed scenarios, then verifies all 1,000 × H × 2 values against the Phase 4 checksum before deriving chart values. Every slot uses its UTC delivery start, plus the London clock display for that instant. The Q10–Q90 band, selected-period quantile table and scenario price statistics describe simulated forecasts. Generation remains uncapped. The source forecast basis uses F/400 MWh clipped to [0,50].

For the generation distribution the exporter sorts the 1,000 equally weighted generated values separately at each half-hour. The inverse empirical CDF is reported at 21 quantile levels, .01, .05, .10, …, .95, .99. The band uses ranks 100, 500 and 900. Decision means, loss ES, Pareto membership and each registered selection are copied directly from the signed frozen grid and decision vectors. The realised five-policy benchmark reads only the existing Phase 4 aggregate. Validation pinball, CRPS and coverage come from separate frozen validation reports covering 90 days.

The public bundle permits attributed distribution summaries, predicted grid aggregates, historical aggregate metrics, chronology and non-reconstructive lineage. WINDFOR input values and the individual paths stay private. In the authorised local bundle each date includes paths S0001 and S0002, plus the first path with any negative price when a further path is necessary. The first negative simulated period is indexed for an explicit counterexample. For each sampled path and frozen strike/risk-weight policy, Python precomputes the signed imbalance volume, imbalance cash-out and gross revenue from the registered contract vector. These cashflows illustrate the model’s joint draw at the historical origin. The held-out benchmark supplies separate observed evidence of negative prices. No realised target vectors or model weights are exported. [Qualified source and rights register](../../phase-2r/source-policy.json)

### Reproduction

The CLI expects the archived predictor-only projection, decision freeze, and frozen conventional fits at their verified private restore locations. Production does not require a data provider connection. The Python stack used for the numerical replay was CPython 3.13, NumPy 2.3.4 and SciPy 1.17.1. Use a fresh, private output directory. The exporter atomically publishes the output after numeric commitments and availability checks pass. Add one or more `--date YYYY-MM-DD` arguments for another unique eligible date set.

```sh
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=src
.venv/bin/python docs/phase-5/export/replay.py \
  --baseline /vercel/p5/primary --frozen /vercel/p5/test \
  --predictors /vercel/p5/predictors.json --output /vercel/p5/replay-export
python3 docs/phase-5/export/verify.py --data docs/phase-5/site/data --access public
python3 docs/phase-5/export/verify.py --data var/private-runs/phase5/provenance-repair/data --access local
```

The verifier checks all referenced files and rejects extras, mismatched hashes, malformed fields, nonfinite numbers, mismatched UTC calendars, incompatible conditional selections and disclosure of private paths or basis. A second numerical export in a separate process yielded byte-identical public and authorised JSON trees. An additional export of 9 July 2026 verified all 303 grid points. A request for 30 October 2025 failed the signed common calendar gate.

Contains BMRS data © Elexon Limited copyright and database right 2026.

### Reproduce the evidence-link repair

The complete numerical exporter and the provenance-only rebuild use the same evidence and catalogue writers. The latter accepts the two pinned Phase 5 replay outputs at `79761edf67e3b0519cbd3c98e0d93fee63384067`. It verifies their resource graphs, rebuilds the evidence and compares all frozen case and benchmark bytes. Run on an authorised machine with the original local edition. The output directory contains private data.

```sh
set -e
umask 077
q=docs/phase-5
repair_dir=$(mktemp -d)
git archive 79761edf67e3b0519cbd3c98e0d93fee63384067 "$q/site/data" > "$repair_dir/before.tar"
tar -xf "$repair_dir/before.tar" -C "$repair_dir"
OPENBLAS_NUM_THREADS=1 python3 "$q/export/refresh_provenance.py" \
  --public-data "$repair_dir/$q/site/data" \
  --local-data "${ISOBAR_REVIEWED_LOCAL_DATA:-var/private-runs/phase5/data}" \
  --output "$repair_dir/editions"
diff -r "$q/site/data" "$repair_dir/editions/public"
python3 "$q/export/verify.py" --data "$repair_dir/editions/public" --access public
python3 "$q/export/verify.py" --data "$repair_dir/editions/local" --access local
python3 "$q/package.py" offline --private-data "$repair_dir/editions/local" --output "$repair_dir/authorised.html"
python3 "$q/package.py" package --output "$repair_dir/public-preview"
cmp "$q/preview/inventory.json" "$repair_dir/public-preview/inventory.json"
cmp "$q/preview/Decision-Journal.html" "$repair_dir/public-preview/Decision-Journal.html"
```
