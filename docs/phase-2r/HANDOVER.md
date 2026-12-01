# Phase 2R handover to the CTO

**Research gate failed. Phase 3 remains on hold.** The five historical dates have complete native forecasts and target samples. The available evidence does not establish that one WINDFOR reading applies to both half-hourly settlement periods. The approved stopping rule therefore closed bulk acquisition before fitting. There are zero historical validation days or scores. The original Phase 2 negative freeze and all prior files remain intact. [Source proof](SOURCE-AND-COVERAGE.md) · [Full acceptance results](#acceptance) · [Command and resource ledger](run-ledger.json)

## Acceptance

| CTO requirement | Disposition | Verified outcome |
|---|---|---|
| A1. Authoritative archive, dated forecast and real targets | PASS on five probes | 15 exact Elexon JSON bodies. 3,016 returned records, 600 selected native records. Per-key latest eligible releases all precede cutoff by 30 minutes. |
| A2. Whole-day coverage, UTC and DST | PASS for timestamp coverage | 23/24/25 hourly keys and 46/48/50 half-hour keys on the relevant dates. Five dated requests per source, including both clock changes, candidate left edge and recent right edge. |
| A3. Native interval evidence | **FAIL** | Hourly timestamps and the half-hour aliases are reproducible. Two-period applicability is unproved. The reviewed support register is empty. |
| A4. Label versioning, anomalies and private-use rights | PASS on probes | Every selected target has a version timestamp. Equal SBP/SSP on 240 keys, ten negative prices, no negative wind or unresolved duplicate winning records. Private bodies, public attributed counts and fingerprints. Historical public availability of training labels is unproved. |
| A5. Bounded acquisition | PASS preflight; bulk withheld | 544,220 bytes captured. Resumable plan bounded to 1,363 requests, excluding retries. The guarded bulk command stopped before transport. Whole-archive coverage and throughput remain unmeasured. |
| B1. Estimand and economics | PASS specification and unit tests | Fixed 1/200 aggregate share, uncapped G in MWh, capped contract basis, signed imbalance and £50/70/90 sensitivities. The 61 MWh fixture is retained intact. |
| B2. Snapshot and decision-time feature separation | PASS on exposed bytes and tests | 600 pinned native-key versions across the three streams. Fit/calibration reject missing or late versions. No outcome lags or independent persistence stream. No member-level fleet or D+7 claim. |
| B3. Fit, calibration, validation and test windows | **FAIL eligibility** | 1,059 mature candidate days. All 14 regular and 21 pilot layouts rejected. Common-day mask empty. Unknown coverage on 1,054 unacquired days. |
| B4. Conventional and later neural protocol | PASS design and reference implementation | Uncapped forecast-residual and seasonal models with fit-only errors, held-out PIT calibration and paired path ranks. Positive-energy mixture and signed Student-t candidate preregistered only. |
| B5. Immutable freeze, independent review and test seal | PASS rejection; positive permit withheld | Negative freeze replayed. Both protocol and brief pinned. Independent reviewer recomputed five seeded three-source traces and withheld approval. Positive signature path tested using temporary fixture keys. Zero test joins or model projections. |
| C1. Regression and successor tests | PASS engineering | 32 original plus 22 successor tests, 54 total. Original Phase 2 public and private-byte replay passed. Static checks and blueprint accounting tests passed. |
| C2. Real fit, calibration and 1,000-path validation | **BLOCKED by A3/B3** | Zero historical fits, donors, paths generated or days scored. Real donor availability, pinball, CRPS, interval coverage/width, correlations, joint tails and financial outcomes unavailable. |
| C3. Independent numerical and reproducibility checks | PASS fixtures only | Recomputed one marginal, a complete path and a validation CRPS from first principles. Both operators reproduced the same 60-day fixture score-file hash. Real numerical reproduction requires a signed real-data permit. |
| Scope, budget and publication | Complete for failed-gate disposition | £0 incremental spend. All changes scoped to the successor study on its review branch. No neural or test evaluation. No self-merge. |

## Deliverables and reproduction

- [Human protocol](PROTOCOL.md) and [machine protocol](protocol.json). [Source and rights register](source-policy.json), [acquisition requests and results](source-ledger.json), [native row commitments](native-lineage.json) and [exposure registry](exposures.json).
- [Feature audit](feature-audit.json), [35 chronological attempts](coverage-audit.json), [negative freeze](freeze.json), [access record](access.json) and [empty real-model manifest](model-inputs.json).
- [Independent review](independent-review.json), [implementation and dependency pins](implementation.json), [checksums](checksums.json) and [offline verifier](verify.py).
- [Acquisition](../../src/isobar/recovery_acquire.py), [version selection and fixed-share adapter](../../src/isobar/recovery_data.py), [freeze and signature verification](../../src/isobar/recovery_freeze.py), [models and scenarios](../../src/isobar/recovery_models.py). [Adapter tests](../../tests/test_recovery_data.py), [freeze tests](../../tests/test_recovery_freeze.py), [numerical tests](../../tests/test_recovery_models.py).

Run from the repository root with the versions pinned in pyproject.toml. Public verification needs no market download. The owner can replay all saved bytes with the second command. A fresh download would be a different snapshot.

~~~sh
PYTHONPATH=src python3 docs/phase-2r/verify.py
PYTHONPATH=src python3 docs/phase-2r/verify.py --raw var/raw/v1_1/study-20261201
VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src python3 tests/test_recovery_models.py --pilot-fixture
PYTHONPATH=src python3 docs/phase-2/verify.py --raw var/raw
~~~

For the deliberately constructed numerical pilot, both runs covered 2,880 validation half-hours and generated 129 private artifacts. Diagnostic output hash 8d9d34fb99e0a6a71df7b52a67da99b0520ef4021f401e2f1e39965131db9bec. No fixture score is a market estimate.

## Review decision

The CTO can close v1.1 as data-unqualified. If retaining the economic question is important, one specific alternative is to preregister the most recent eligible hour-start forecast as an explanatory feature for each half-hour, with a 0/30-minute within-hour indicator. That would be an explicit statistical convention and would require a new version, its own chronological freeze and a fresh source review. Authoritative Elexon/NESO confirmation that the original forecast is valid for both periods throughout the study would instead address the existing evidence gap. Neither option has been executed.

Review branch **zitang/phase-2r-data-recovery**. Parent main **207cb2f74adf28d816c2022dc3dcf28789ee00bc**. Implementation revision **b44533d9a79a940d3effd9235f5f658ec684bed3**. The review branch carries the evidence commit above that revision. The engineering workspace's primary Git metadata is protected, so publication uses GitHub’s authenticated ref and tree APIs after local diff inspection in isolated staging. Account attribution and commit-signature status are verified separately.

**CEO Action** — None required.
