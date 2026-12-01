# Phase 2S · CTO handover

**Close the V1 historical modelling track for this sprint.** The new hour-start predictor passed the sampled data checks, including both clock changes. The newly acquired seven-day batch was complete. The measured browser route would need approximately 168 minutes to finish the archive with the preregistered headroom. The bulk budget was 90 minutes. The independently reviewed freeze withheld fit permission. Real validation, including any comparison of the two offsets, remains unavailable.

## What was recovered

| Source | New requests | Returned provider rows | Selected pilot keys |
|---|---:|---:|---:|
| WINDFOR publication window | 1 | 2,744 | 168 native forecast hours |
| FUELHH WIND dated batch | 1 | 336 | 336 half-hour wind labels |
| Latest DISEBSP settlement date | 7 | 336 | 336 half-hour price labels |
| **Total for 8–14 January 2024** | **9** | **3,416** | **336 joint half-hours** |

The 667,520 newly captured bytes are preserved with hashes, source URLs and retrieval times. Seven captures have OS download timestamps and two use first local observation. Four unconfirmed transfers were reissued once. Browser wire status and server-side transaction counts are unknown. Separately replayed 544,220 bytes from 15 previous receipts. Together these cover 12 delivery days and 576 common half-hours, 288 at each offset. Every feature retains its exact UTC hour-start, selected forecast publication, source row fingerprint and offset. Independent lineage hashes matched on all 12 days. The 23-hour spring and 25-hour autumn days contributed 23 and 25 records per offset, respectively. Source validity at the half-hour and real forecast skill remain distinct questions. [Sources and receipts](sources.json) · [Coordinate checks](coordinates.json) · [Independent review](independent-review.json)

## Transport decision

The direct serial client made one request and returned Darwin DNS error 8 before receiving provider bytes. The authorised browser route completed and checked nine unique URLs in 53.844323 seconds, including setup, transfer retries and receipt capture. This measures this environment end to end. It does not measure Elexon server latency.

Of 1,363 distinct full-plan requests, 14 exact IDs are reusable: all nine pilot requests and five earlier single-date prices. The previously acquired daily wind and forecast probes differ from the weekly full-plan requests. That leaves 1,349 requests. At the observed 5.98 seconds/request the unbuffered estimate is 134.51 minutes. The 25% headroom gives **168.14 minutes**. The threshold to fit within the cap is **3.20 seconds/request before headroom**. The bulk command rejected the run before transport. Elexon documents a dated latest-run price endpoint and an archive of issued IRIS messages. Using the latter as an equivalent latest snapshot would require a separately demonstrated reconciliation and throughput measurement. [Transport ledger](transport.json) · [Elexon price API](https://bmrs.elexon.co.uk/api-documentation/endpoint/balancing/settlement/system-prices/%7BsettlementDate%7D) · [IRIS archive](https://github.com/elexon-data/insights-docs/blob/main/docs/iris_archive.md)

## Acceptance

| Requirement | Result | Evidence |
|---|---|---|
| Publish a distinct protocol before new market acquisition | PASS | Registration at 18:31:17 UTC, before the first network attempt at 18:32:33 UTC. Original v1.0/v1.1 designs and freezes preserved. [Preregistration commit](https://github.com/Zitang123/Isobar/commit/67dfcfef46d86af1399631ac8b30b8a0a9954da8) |
| Exact native timestamp, offset, release and exposure | PASS on observed sample | All 576 joint keys have an exact pre-cutoff native winner. No interpolation or provider-duration assumption. All six original exposed dates retained. The seven new days were processed by machine and only metadata reached the modeller/reviewer. [Protocol](PROTOCOL.md) · [Exposure](exposures.json) |
| Fixed-share economics and retrospective labels | PASS specification and observed adapters | Fixed 1/200 FUELHH share, generation uncapped, contract basis capped at 50 MWh, signed indicative price. Acquisition orders FUELHH by publication and DISEBSP by creation. Historical price publication is unproved. [Machine specification](protocol.json) |
| Multi-day acquisition before scaling | PASS pilot, **FAIL scale** | Two true seven-day requests and seven dated price requests returned complete data. The measured route exceeded budget. Serial HTTP from this environment could not resolve the host. [Transport](transport.json) |
| Chronology, coverage and donor capacity | **FAIL coverage** | Of 1,059 mature days, 12 were checked and the other 1,047 remain unknown. All 14 regular and 21 pilot windows failed. No real calibration bank or donor-capacity estimate. [Window attempts](windows.json) |
| Independent signed permit and test isolation | PASS rejection | Withheld real approval, zero real projections, zero test outcome joins. Separate Ed25519 fixture proved positive signing/verification and rejection of modified offset evidence. [Freeze](freeze.json) · [Access ledger](access.json) |
| Real conventional validation and offset diagnostics | **BLOCKED** | Zero market fits, calibration runs, paths or scored days. Bias, coverage, pinball, CRPS and dependent-path accuracy at offsets 0/30 and combined are uncomputed. [Model manifest](models.json) |
| Engineering and reproducibility | PASS | All 54 predecessor tests and 13 new tests passed. Both earlier private-data replays passed. An independent numerical fixture run and the lead's rerun produced the same score-file hash. [Resources and commands](run-ledger.json) |
| Publication and scope | PASS for failed-gate deliverables | £0 additional spend. Changes are reviewed on the scoped branch. Original data and model-side projections are private. No Phase 3, neural training or UI changes. |

At the latest mature anchor, the preferred 365-day layout had 528 qualified fit half-hours out of 19,200, zero out of 8,638 in calibration and zero out of 4,322 in validation. Its blind test section contained 48 observed of 17,520 expected half-hours, all on the already-exposed 24 November 2026. No test range was selected. The scan retained every denominator and rejection reason. These are coverage counts, not measures of provider-wide missingness.

## Reproduction and January handoff

From the repository root using the pinned dependencies, the public verifier needs only the checkout. The private mode also needs the two original local snapshot directories. Its source audit keeps target values out of terminal output.

~~~sh
PYTHONPATH=src python3 docs/phase-2s/verify.py
PYTHONPATH=src python3 docs/phase-2s/verify.py --private
VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src python3 tests/test_signal_models.py --pilot-fixture
PYTHONPATH=src python3 -m isobar.signal_acquire gate
~~~

The conventional engine now supports generation residual pools with an offset-preserving backoff, separate offset bias and probabilistic scores, grouped calendar bootstrap summaries and 1,000 paired scenarios per eligible validation origin. The invented 60-day fixture processed 1,440 periods at each offset and reproduced validation digest 07b41b21b5b899e37d1c387e7c292a635055d5f8a5846dd8c2830454ae84a3cf. This verifies code reproducibility only. [Acquisition](../../src/isobar/signal_acquire.py) · [Audited mapping](../../src/isobar/signal_data.py) · [Signed fit gate](../../src/isobar/signal_freeze.py) · [Baselines and scores](../../src/isobar/signal_models.py)

If a later programme authorises a new transport measurement, the following runs only the nine-request serial pilot from a network-enabled host with a fresh private snapshot directory. Historical measurements from the browser cannot qualify serial HTTP. Its speed elsewhere remains unmeasured. Preserve the predecessor snapshot for the five-day replay. The script saves exact bytes under objects/<SHA256>, exact request receipts under receipts/, and its clock evidence under measurements/. A successful pilot alone gives no fit permission.

~~~sh
PYTHONPATH=src python3 -m isobar.signal_acquire pilot --store var/raw/v1_2/january-http-pilot
PYTHONPATH=src python3 -m isobar.signal_acquire gate --store var/raw/v1_2/january-http-pilot
~~~

Review branch: **zitang/phase-2s-hour-start-signal**. Base: **dd4e2520b3df4856b9ff3c75b6d8522d543d334e**. The engineering revision, dependency and protocol hashes are pinned below the evidence commit. Git publication used the authenticated account and an independent staging tree because the primary local Git metadata is protected. [Implementation pins](implementation.json) · [Checksums](checksums.json)

Contains BMRS data © Elexon Limited copyright and database right 2026.

**CEO Action** — None required.
