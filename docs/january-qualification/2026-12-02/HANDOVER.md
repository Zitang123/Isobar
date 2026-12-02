# January qualification and conventional validation

On 2 December 2026 the London host acquired all 1,363 registered historical requests within budget. Both conventional baselines ran on 90 real validation days. A clean independent worker reproduced the scores and all 189 private output hashes. The 365-day final test remains sealed. The January workstream ran early at the CEO's request. [Scores by target and offset](BASELINES.md) · [Independent audit and commands](AUDIT.md)

| Acceptance gate | Result | Observed evidence |
|---|---|---|
| Current GitHub main and December replay | Pass | Base b7efa7d8564e6357d87e66dcaa0b180a6b453588 and all 123 tracked blobs matched. All 67 inherited tests and three offline phase verifiers passed. The old negative freeze remains valid for its own snapshot. |
| Fresh direct-HTTP pilot | Pass in London | Local DNS failed before HTTP. The separate private London host resolved data.elexon.co.uk and captured all nine HTTP 200s in 2.629951 seconds, zero retries. Both seven-day datasets and all daily price receipts passed replay. |
| Archive throughput and preservation | Pass | 1,349 requests remained after the nine fresh pilot IDs and five immutable price receipts. With 25% headroom and 5,400 seconds, the ceiling was exactly 4320/1349 seconds per request. The estimate was 492.750542 seconds. Bulk process wall time was 449.577 seconds. The archive contains 117,608,680 bytes of successful provider bodies, 1,358 fresh responses and five reused originals. |
| Versions, UTC, DST, exposure and coverage | Pass for retrospective research | All 1,059 days and 50,832 periods qualified. Each offset has 25,416 periods. All six DST transition days reconciled. The audit excluded 231,273 post-cutoff forecast records. The first two candidate windows overlapped the previously exposed 24 November 2026. |
| Chronology and independent permission | Pass | Selected 376 fit, 180 calibration, 90 validation and 365 blind-test days, with three eight-day guards. Each selected block had 100% eligible days and periods. Signed permission covers the two conventional baselines on three private projections. |
| Conventional evaluation and reproduction | Pass with calibration warning | At each offset 2,160 validation periods, 4,320 combined. Each model produced 1,000 paired paths per day from 179 eligible exact-length donor starts. WINDFOR generation CRPS was 2.6004 MWh versus 6.1349 seasonal. Nominal 90% generation coverage was 84.44% and 83.22%, respectively. |
| Private data, final test and resources | Pass | Only signed model projections entered the two distinct validation workers. Both had closed egress during fitting. Private archive and model outputs were independently read back from authenticated storage and hashed. Zero test outcomes scored. Incremental spend £0. |

## Commands and evidence

The host used CPython 3.13.18, NumPy 2.3.4 and SciPy 1.17.1. The initial project runner produced a separate local DNS failure. Its complete command, timings and December receipt references are preserved in [local run](run.json) and [local attempt manifest](snapshot-manifest.json). The [London transport report](london-transport.json) contains the nine HTTP statuses, attempt counts, native receipt and body hashes, clock, DNS response, bulk process metadata and full archive commitment. The [private backup commitments and independent numerical replay](reproduction.json) identify the project-scoped stored objects. Keep access credentials outside Git.

~~~sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3 -m unittest discover -s tests -v
python3 docs/phase-2/verify.py --raw var/raw
python3 docs/phase-2r/verify.py --raw var/raw/v1_1/study-20261201
python3 docs/phase-2s/verify.py --private
# Actual private London checkout and paths
uv python install 3.13
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python numpy==2.3.4 scipy==1.17.1
.venv/bin/python -m isobar.signal_acquire pilot --store var/raw/v1_2/london-direct-20261202
.venv/bin/python -m isobar.signal_acquire gate --store var/raw/v1_2/london-direct-20261202 --old var/raw/v1_1/study-20261201
.venv/bin/python -m isobar.signal_acquire bulk --store var/raw/v1_2/london-direct-20261202 --old var/raw/v1_1/study-20261201
.venv/bin/python docs/january-qualification/run_baselines.py --bundle /vercel/model-inputs --permit-sha256 9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87 --output /vercel/model-results/primary
.venv/bin/python docs/january-qualification/run_baselines.py --bundle /vercel/model-inputs --permit-sha256 9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87 --output /vercel/model-results/replay
~~~

Fresh runs need previously absent output directories. The regenerated snapshots record the versions returned on their own retrieval dates. Use the pinned private archive for exact replay. The outcome measures refer to a hypothetical 1/200 share of metered national wind and indicative imbalance prices. The historical first publication of the selected revised prices is unproved. These results support a retrospective validation comparison. The holdout, producer-level economics and commercial performance remain unevaluated.

| SHA-256 commitment | Digest |
|---|---|
| Complete raw manifest | d8113b018cf1539463908691493004a7ec1f40eda8ccbefc4dff1bf2a18db1eb |
| Exact private archive backup | 8ab736fd4d6880200bb4d7fc55f4f18eb66ffa2f324245fcbc66cb98d937e834 |
| December v1.2 negative freeze | ce044d345e03b52e96c2adfc8befe42cbc82e9d871567cfa89c1b1d295df1104 |
| January signed fit permit | 9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87 |
| Reproduced public baseline scores | e7344bae8d0fa919d22483139a98b63e6b6425efac500a8245462c816b7cc51f |

Contains BMRS data © Elexon Limited copyright and database right 2026.

**CEO Action** — None required.
