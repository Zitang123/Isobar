# Reproducing the Phase 4 decision experiment

The public checks use Python 3.13, NumPy 2.3.4, SciPy 1.17.1, OpenSSH and the Europe/London time-zone database. Start at the reviewed Phase 3 SHA `1e6fe92beec5eff4531713dd0196f67c01265f27` to check the 72 inherited tests and the two research signatures. The prejoin Phase 4 source and decision commitments are in `6f828f527da9bff507edfebb4ccf52337c72785d`. For the complete public check use the Phase 4 handover revision.

```sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1
python3 -m unittest discover -s tests
sh docs/phase-4/verify-phase4.sh
```

The complete suite contains 81 cases. A historical failure-status fixture prints a blocked acquisition status even on a successful test run. Use the runner's exit status and summary. The public check verifies the actual permit, SHA-256 links and agreement of the two reported calculations. It requires no access to the source archive. [Test evidence](fixture-evidence.json)

## Custody and prediction

The following commands give equivalent invocations with the run's input/output locations. Private archive paths, byte lengths and digests are recorded in the Phase 3 run and Phase 4 storage receipt. Restore only the raw archive and original blind qualification to the custody worker. Restore only the four approved fit/calibration/validation/permit files and frozen model artifacts to the inference worker. Both workers verified compressed archive SHA-256 and size before extraction. They disabled network egress outside scoped private transfers. All research data and ledger paths below are private. Output directories must be fresh. [Phase 3 private commitments](../phase-3/run.json)

```sh
cd /vercel/Isobar
export PATH="/vercel/Isobar/.venv/bin:$PATH" PYTHONPATH=src OPENBLAS_NUM_THREADS=1
p4=/vercel/p4
phase=docs/phase-4
raw=var/raw/v1_2/london-direct-20261202
bundle=var/private-runs/january-20261202/auditor
pred=var/private-runs/phase4/predictor

# Custody. This command opens only WINDFOR forecast receipts.
python "$phase/audit.py" predict --raw "$raw" --bundle "$bundle" --out "$pred"

# On the predictor worker. Restore only the forecast-only export under $p4/predictors.
model_args=(--bundle "$p4/inputs" --baseline "$p4/primary" --neural "$p4/neural")
test_args=(--split test --predictors "$p4/predictors/predictors.json"
  --predictors-sha256 0538abc9b8e612ef1d0f661c5323027c63bd2a7f8cd9632db157672e6b56d009)
python "$phase/audit.py" models --baseline "$p4/primary" --neural "$p4/neural" --out "$p4/model-check.json"
python "$phase/predict.py" "${model_args[@]}" --split validation --output "$p4/validation"
python "$phase/score.py" validation --decisions "$p4/validation" --approved-labels "$p4/inputs/validation.json" --out "$p4/validation-score"
python "$phase/predict.py" "${model_args[@]}" "${test_args[@]}" --output "$p4/test"
python "$phase/predict.py" "${model_args[@]}" "${test_args[@]}" --output "$p4/policy-replay"
python "$phase/replay_check.py" --primary "$p4/test" --replay "$p4/policy-replay" --output "$p4/replay-check.json"
python "$phase/predict_summary.py" --validation "$p4/validation" --test "$p4/test" --output "$p4/forecast-verification.json"
python "$phase/audit_gate.py" inspect --decisions "$p4/validation" --predictors "$p4/inputs/validation.json" --model-check "$phase/model-check.json" --split validation --out "$p4/validation-audit.json"
python "$phase/audit_gate.py" inspect --decisions "$p4/test" --predictors "$p4/predictors/predictors.json" --model-check "$phase/model-check.json" --split test --out "$p4/test-audit.json"
python "$phase/score.py" bootstrap --split test --out "$p4/bootstrap-test.json"
```

The command block uses Bash arrays. The held-out freeze contains scenario digests, donor commitments, weights, UTC key commitments, all 101 grid results and complete chosen contract vectors. The retained Phase 3 files and predictor-only projection allow deterministic regeneration of each path. The second inference verified byte equality of all three result files. [Forecast aggregate](forecast-verification.json) · [Repeat inference](replay-check.json)

## Independent gate and the consumed scoring event

The auditor reopened every frozen contract vector against the independent predictor projection, checked the Pareto frontiers and tie rules, then reproduced validation from the authorised validation outcomes. The seven-day inference uses shared, overlapping calendar blocks sampled with replacement. Resampled daily mean and fractional-tail ES are both recomputed in each replicate.

```sh
# Original independent-custody operations, shown for the audit record.
python "$phase/score.py" validation --decisions "$p4/validation" --approved-labels "$bundle/projections/validation.json" --out "$p4/validation-auditor-score"
python "$phase/audit_gate.py" replay --split validation --scoring "$p4/validation-auditor-score" --decisions "$p4/validation" --out "$p4/validation-actual-replay.json"
python "$phase/audit_gate.py" candidate --checkpoint 6f828f527da9bff507edfebb4ccf52337c72785d --raw "$raw" --bundle "$bundle" --predictors "$pred/predictors.json" --test "$p4/test" --validation "$p4/validation" --validation-score "$p4/validation-auditor-score" --replay "$p4/replay-check.json" --bootstrap "$p4/bootstrap-test.json" --out "$p4/permit.json"
python "$phase/audit_gate.py" verify --permit "$phase/permit.json"
```

The reviewer signed the candidate under the Phase 4 SSH namespace. The broker then made a create-only reservation for this holdout in durable private storage and verified its bytes by reading it back. The custody worker bound that receipt to the permit and consumed its unique local marker before the first target join. The historical join command was `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src .venv/bin/python docs/phase-4/audit_gate.py join --raw var/raw/v1_2/london-direct-20261202 --bundle var/private-runs/january-20261202/auditor --predictors var/private-runs/phase4/predictor/predictors.json --test /vercel/p4/test --permit docs/phase-4/permit.json --reservation /vercel/p4/reservation.json --out /vercel/p4/test-score`. The independent replay below operates only on the frozen decision directory and the completed ledger. It independently calculates all five daily cashflows, exact tail integrals and the primary intervals for three block lengths. Reproduction after the scoring event uses this replay.

```sh
python "$phase/audit_gate.py" replay --split test --scoring "$p4/test-score" --decisions "$p4/test" --out "$p4/ledger-reproduction.json"
```

Each half-hour retains the signed indicative settlement price. The day is the unit of weighting, including on 46- and 50-slot days. Private storage carries the matched realised ledger, weights and per-origin decision data. Public results contain aggregate measurements, commitments and the computational reviewer's signature.
