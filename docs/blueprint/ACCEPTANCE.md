# Phase 1 acceptance · engineer review

**Disposition: ready for CTO review.** PASS below means the stated Phase 1 artifact or check exists and was examined. CONDITIONAL identifies a genuine qualification dependency. The blank freeze fields are deliberate. They cannot be used as a signed experiment configuration. The [research protocol](RESEARCH-PROTOCOL.md) defines the future release conditions; the [handover](HANDOVER.md) records publication and commands.

| Brief requirement | Result | Evidence and boundary |
|---|---|---|
| A1 · independently reproduce the provider samples | **PASS** | Four independently retrieved responses. A second Python replay checked fields and counts and reproduced all four SHA-256 hashes of displayed JSON. The national forecast, metered actual and system price share the same UTC delivery key. Transport bytes remain a later acquisition requirement. [Recheck](PHASE-0-RECHECK.md) · [timestamped manifest](checks/source-ledger.json) |
| A2 · late forecast, clock, mechanism and rights | **PASS** | Five April 2018 records have a creation time after delivery. Advertised NESO timetable, single-price settlement, D+1 indicative revision, BMRS-specific terms, NESO licence and hosted weather restrictions checked against providers. [Source and rights ledger](PHASE-0-RECHECK.md) |
| A3 · design feasibility / full data qualification | **CONDITIONAL** | Evidence supports the study design. Effective-dated population match, cutoff release proof, D+7 target vintages, artefact rights, coverage and continuous holdout remain open. Illustrative quote explicitly retained. [Qualification criteria](RESEARCH-PROTOCOL.md) |
| A4 · settlement signs, units, boundaries and degeneracy | **PASS** | Seven expected settlement totals, four rejected bound breaches, fractional/tied/negative ES, 46/48/50 local calendars and cutoff conversion, flat K=P case. Independent rational ES threshold/ordered-tail identity across 16 cases and a separate 101-policy toy optimum. [Checker](checks/check_math.py) · [second derivation](RESEARCH-PROTOCOL.md) |
| B1 · data and leakage contract | **PASS — design** | Event, issue, availability, revision, retrieval, immutable hash and units separated. Per-version evidence, systematic exclusions, DST, train-only transforms, D+7 target cutoffs, guard days, outcome-blind dates and explicit already-inspected date exclusion. [Data contract](TECHNICAL.md) · [freeze spec](protocol-template.json) |
| B2 · physical, joint, risk and contract model | **PASS — design** | Bounded MWh, signed price support, joint intraday paths, signed revenue, loss/ES convention, fractional tail mass, 101 feasible hedges, fixed comparators and objective degeneracies. [Decision specification](RESEARCH-PROTOCOL.md) |
| B3 · statistical and neural design | **PASS — design** | Three conventional controls and one own-trained network; bounded mixture and signed Student-t marginals, held-back calibration, shared path identities, budget, proper scores, tail and dependence diagnostics; prospective equivalence excluded. [Models and scoring](RESEARCH-PROTOCOL.md) |
| B4 · interfaces, resources and failure handling | **PASS — design** | Typed source, feature, marginal, scenario, policy, ledger, metric and evidence boundaries. Idempotent raw storage, atomic manifest publish, sealed scoring, explicit reader failure modes, proposed CLI and read-only endpoints. [Architecture](TECHNICAL.md) |
| B5 · Phase 2–6 sequence and gates | **PASS — design** | Ordered dependencies, independent review, required evidence, optional work, phase-specific stops and release choices. [Execution sequence](TECHNICAL.md) |
| B+1 · real-data threshold and fallback | **PASS — preregistration** | ≥95% matched slots and complete days per block. Preferred 365-day test, ≥180 consecutive complete days, ≥15 day-equivalents of tail mass, fallback 240-day descriptive-only. Dates and actual counts await audit. [Protocol](RESEARCH-PROTOCOL.md) |
| B+2 · synthetic use and retention | **PASS — preregistration** | Explicit fixture, synthetic stress, forecast scenario and historical classes. Train-only conditional paired-residual augmentation is optional and disabled by default. Generator admission, equal budgets, identical real evaluation, calibration and downside retention rules specified. [Data-use matrix](RESEARCH-PROTOCOL.md) · [rules](protocol-template.json) |
| B+3 · candidate technology and provenance | **PASS — comparative evidence** | Compared official-residual, own MLP, GluonTS DeepAR and the exact Chronos-Bolt Tiny code/checkpoint. Reviewed licence metadata, output support, covariates, native horizon, lead-time gap, memory and contamination. Zero additional pretrained comparators selected for V1. No weight or performance tests claimed. [Candidate matrix](TECHNICAL.md) |
| B+4 · engineering reuse | **PASS — comparative evidence** | Compared direct public endpoints with legacy keyed adapter; checked tagged scientific, chart and browser libraries, licences/maintenance, local versions, build costs and relevant installed workflows. No new package or service required in this phase. [Engineering matrix](TECHNICAL.md) |
| B+5 · evidence standard | **PASS — preregistration** | Realised primary utility difference, fixed K/λ, common-day rule, paired bootstrap recomputed ES, signed decision rule and block sensitivity. Calibrations, sharpness, joint tails and negative results are reportable. [Protocol](RESEARCH-PROTOCOL.md) |
| B+6 · V2 extensibility and required addenda | **PASS — design** | Data-use and candidate matrices, machine-readable freeze template, January extension map and replacement acceptance conditions. Each records present evidence, proposed use and unresolved work. [Technical](TECHNICAL.md) · [template](protocol-template.json) |
| C1 · two concrete first screens | **PASS — rendered** | Identical four constructed paths, day, quote, capacity and hedge. A is a dense terminal; B follows the decision through its evidence. [Comparison](mockups/directions.jpg) |
| C2 · full chosen workflow on desktop and narrow screens | **PASS — rendered** | Six paired views, separate exceptions sheet, 14 SVGs including the alternative. Qt rendered all 14; 666 text elements checked for clipping and same-baseline overlaps. Both benchmark screens show four Unscored entries. [Gallery and storyboard](VISUAL.md) · [renderer check](mockups/verify-exports.py) |
| C3 · evidence, interventions, states and accessibility | **PASS — design** | Exact fixture legend on every plate, signed axes, tokens, keyboard/reduced-motion specification, shared path/period navigation, stale/loading/empty/infeasible/error/missing states. Direct summation and closed form independently agree on the visual fixture. Interactive browser and human tests belong to Phase 5. [Spec](VISUAL.md) · [integrated checker](checks/check_blueprint.py) |
| Publication, scope, identity and stop | **PASS — remote branch; local checkout unsynchronised** | Reviewed changes limited to docs/blueprint. The remote tree is checked against the staged tree from the actual remote main base, preserving pre-existing user files. No application code, training, deployment, live orders or paid services. [Git and verification receipt](HANDOVER.md) |

## Reproduce the review

From the review branch root, run the following. Qt is needed only to reproduce the raster checks. The SVGs and comparison image can be viewed directly. Run the sample recheck with networking, or add the private capture directory flag described in the evidence ledger.

```sh
python3 docs/blueprint/checks/check_math.py
python3 docs/blueprint/checks/check_blueprint.py
python3 -m json.tool docs/blueprint/protocol-template.json >/dev/null
QT_QPA_PLATFORM=offscreen /opt/anaconda3/bin/python docs/blueprint/mockups/verify-exports.py --out /tmp/isobar-phase1-review
python3 docs/blueprint/checks/recheck_samples.py
```

To run the independent exact-arithmetic appendix without copying the worked examples by hand:

```sh
python3 - <<'PY'
from pathlib import Path
text = Path('docs/blueprint/RESEARCH-PROTOCOL.md').read_text()
fence = chr(96) * 3
code = text.split(fence + 'python\n')[-1].split(fence)[0]
exec(compile(code, 'reviewed-protocol-appendix', 'exec'))
PY
```

**Approval boundary.** First CTO technical review, then CEO selection of the architecture, evaluation protocol and visual direction. Phase 2 may begin acquisition and qualification only after those decisions. Fitting additionally requires the signed, populated manifests and every applicable data gate above.
