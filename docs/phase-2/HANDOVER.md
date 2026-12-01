# ISOBAR V1 Phase 2 · CTO handover

**Recommendation: hold Phase 3.** Release-time provenance and compatible historical populations failed qualification. The pipeline, baseline models and joint scenario generator reached offline verification. No historical model was fitted, no holdout was opened and no financial outcome was estimated.

- **Gate A — FAIL.** Twelve bounded official requests produced 256 response rows including repeats. Seven NESO issues were definitely late. The two WINDFOR vintages at the January reference key disagree with the incentive forecast. DISEBSP exposes the latest run. FUELHH returns an original publication on the two tested query axes. The D+7 target histories and compatible fleet denominator remain unresolved. [Source evidence and repair options](SOURCE-AND-COVERAGE.md)
- **Gate B — CONDITIONAL.** The 1 January 2024–24 November 2026 mature candidate has 50,832 half-hours over 1,059 days. No intervals qualified. Fourteen calendar layouts failed. The freeze is explicitly incomplete. The auditor withheld a fit permit. [Coverage attempts](coverage-audit.json) · [Freeze](protocol-freeze.json) · [Independent review](independent-review.json)
- **Gate C — CONDITIONAL.** Three reference models and each model’s calibrated joint distribution passed numerical tests. Two invented-data duration runs each processed 90 validation origins, 4,320 intervals per model and 1,000 paths per model/origin/seed. Real validation remains at zero origins. [Baseline and scenario report](BASELINES.md)
- **Verification — PASS.** 32 automated tests, offline wheel install, 4/4 Phase 1 replay matches, blueprint regressions, 14 rendered SVGs and two deterministic duration runs. Peak RSS across the final duration runs was 0.134 GiB. One numerical thread. Incremental spend £0. [Acceptance matrix](ACCEPTANCE.md) · [Run ledger](run-ledger.json)

| Fingerprint | SHA-256 over published file bytes |
|---|---|
| Bounded source and vintage receipts | 1b82476403b56f8c67f21ed46ca8ff4e9acca11db6a37788a08d8f5275749715 |
| Feature rejection audit | 60486d86d35db8879a38ccc22b12b33c3439e6b6db1a42af7c4dbf856bc964e3 |
| Outcome-blind coverage audit | 3e904898a6b3fd76bd63c1c5a9b6ebebd8aa796b2166973855ccaee2fb1ab974 |
| Incomplete freeze | cbdd13637fa6bcb0351554c3e6e99d7ba561514340ee24ad446c402faa66183e |

The branch is `zitang/phase-2-baseline`, based on merged `main` at `4260c57572cd3281de3aa83c96f7377a5b989d01`. The frozen implementation revision is `e9e8f25106ca712e48fabe9b2fb6eebc51414cff`. The evidence commit follows it on the review branch. The primary checkout’s Git metadata is stale/read-only. Publication used the authenticated GitHub connection, an independently reconstructed base tree and named-file comparisons. GitHub account attribution and a cryptographic commit signature are separate checks; the implementation commit is unsigned. [Implementation](https://github.com/Zitang123/Isobar/commit/e9e8f25106ca712e48fabe9b2fb6eebc51414cff) · [Review branch](https://github.com/Zitang123/Isobar/tree/zitang/phase-2-baseline) · [Complete change](https://github.com/Zitang123/Isobar/compare/main...zitang/phase-2-baseline)

## Reproduction

From the branch root using CPython 3.13.2, NumPy 2.3.4, SciPy 1.17.1 and the recorded GB timezone database, run the public checks below. The public replay verifies the dated receipts and re-derives the incomplete freeze and attempts byte for byte. Source bodies remain private.

```sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
python3 -m unittest discover -s tests -v
python3 docs/blueprint/checks/check_math.py
python3 docs/blueprint/checks/check_blueprint.py
python3 docs/phase-2/verify.py
python3 tests/test_references.py --duration-fixture
```

An owner with this session’s private vault may run the two additional checks below. Use a fresh output directory for the negative assessment. Receipt and result writers preserve completed snapshots.

```sh
python3 docs/phase-2/verify.py --raw var/raw
python3 -m isobar assess --output var/private-runs/assessment-replay
```

The clean-install check built a pure-Python wheel with the locally available build backend, then installed it without network access into a fresh runtime venv sharing the pinned scientific libraries. These commands reproduce that path on the project Mac.

```sh
mkdir -p var/private-runs/build-review/wheels
/opt/anaconda3/bin/python3 -c 'import setuptools.build_meta as b; print(b.build_wheel("var/private-runs/build-review/wheels"))'
python3 -m venv --system-site-packages var/private-runs/build-review/venv
var/private-runs/build-review/venv/bin/python -m pip install --no-index --no-deps var/private-runs/build-review/wheels/isobar_research-0.2.0-py3-none-any.whl
env -u PYTHONPATH var/private-runs/build-review/venv/bin/python -m unittest discover -s tests -v
```

The `validate` command requires the auditor’s approved canonical freeze digest before opening model-side input files. Only the fit, calibration and validation projections are addressable. Anyone rerunning an actual qualified study must also establish an independently restricted worker environment. No usable historical permit exists for this run.

**CTO decision.** Review the negative qualification and the bounded evidence-repair route. Any change of forecast, target vintage, population or study dates requires an explicit pre-fit amendment. Phase 3 remains closed.

**CEO Action — None required.**
