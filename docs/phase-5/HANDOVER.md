# Phase 5 · Decision Journal

**Ready for CTO review.** The six-screen journal replays frozen WINDFOR residual forecasts, contracting choices and the Phase 4 benchmark. The public-safe edition opens as a single offline HTML file. The authorised local edition adds forecast basis values and selected paired paths with signed cashflows. Both editions use the same 365-day benchmark.

**The primary comparison remains inconclusive.** Neural minus WINDFOR realised utility was **+£874.83/day**, with a paired seven-day-block 95% interval of **−£1,691.58 to +£3,092.18/day**. Neither optimised policy established an advantage over no advance commitment at £70/MWh and risk weight 0.25. WINDFOR residual remains the reference. All cashflows describe retrospective gross outcomes for a hypothetical 1/200 national wind share under illustrative contract terms.

## Open the preview

From the checkout on macOS, the first command opens the public file and the second opens the private replay prepared on the authorised workstation.

```sh
open docs/phase-5/preview/Decision-Journal.html
open var/private-runs/phase5/provenance-repair/Decision-Journal-Authorised.html
```

The HTML also opens directly in a desktop browser on other operating systems. GitHub's file viewer displays source. Download the HTML for an interactive replay. To serve the qualified static files on a loopback address, run the command below and open the printed URL.

```sh
python3 docs/phase-5/package.py serve --port 4315
```

[Offline public preview](preview/Decision-Journal.html) · [Build the static ZIP](#reproduction-and-bounds) · [File inventory](preview/inventory.json) · [Actual browser walkthrough](qualification/walkthrough.webm)

## Follow a case

1. **Overview.** Choose 1 November 2025. The D−1 cutoff was 31 October at 10:00 UTC. The frozen WINDFOR policy chose an 80% hedge at £70/MWh and λ = 0.25. SP25 starts at 12:00 UTC.
2. **Forecast.** Keep SP25 selected. Its simulated median is **44.315 MWh**. Open *Exact values* to see the exported quantiles. On the authorised edition, the dashed basis uses the decision-time WINDFOR shape. Generation remains uncapped and only the contract basis is clipped to 0–50 MWh.
3. **Scenarios.** In the authorised edition choose *Inspect negative price*. Both axes select the same scenario and UTC period. The exact table shows the signed price, generation, contracted volume, imbalance, cash-out and gross cashflow for that one simulated slot. The public edition labels the individual path and official numeric basis as restricted. Historical negative-price aggregates remain available in Benchmarks.
4. **Decision.** Set the manual preview to 51%. Mean simulated gross revenue is **£139,296.72/day** and 95% expected shortfall of loss is **−£80,826.04/day**. The frozen 80% choice stays visible. Changing a registered term selects its previously frozen policy. All 101 hedges have exact values and a Pareto-membership flag.
5. **Benchmarks.** All five realised policies share 365 days, 17,520 half-hours and 18.25 tail-day equivalents. The no-advance-contract rule appears by default. The historical table keeps its primary contract terms when a forecast preview changes.
6. **Evidence.** Follow the chart or decision trace to its full-precision value, export hash, upstream commitment, run, source attribution, revision and cutoff. Open 19 January 2026 for a second winter origin. Both clock changes are available, including all 50 distinct UTC keys on 25 October.

## Acceptance

| Gate | Observed result |
|---|---|
| Parent and inheritance | Resumed `zitang/phase-5-research-platform` at `a2ba97758f42c1c646bb14471393c7a33cf9dd19`, two commits after reviewed Phase 4 revision `dadd0331f70d89ddde1cb6325a77ec411e24d975`. All 81 inherited tests and the new wrong-source regression passed. The public verifier checked the Phase 3 signatures and the Phase 4 signed permit, five policies, three paired intervals and the original one-event ledger links. |
| Historical replay | The original export replayed and hashed all 1,000 paired forecast paths for each of four preselected origins. The complete tensors matched the Phase 4 commitments. Repeated export reproduced every JSON byte. No new fit, tuning, target join or held-out scoring event. [Export evidence](export/verification.json) |
| Read contract | Each edition has nine verified JSON resources, 192 half-hours and 1,212 grid rows. The catalogue records all 365 eligible dates. The original export also checked 9 July 2026. The four-date preview correctly labels it eligible but unbundled. Public files contain zero individual paths. Eight selected paths are available in the private local replay. [Typed contract](export/contract.d.ts) · [Public manifest](site/data/v1/manifest.json) |
| Source traces | The retained source trace reconstructed the 500th of 1,000 wind draws at SP25, and independently opened the immutable frontier at index 51. Both full-precision values matched the exported records and the actual browser table. [Source trace](qualification/source-trace.json) |
| Interaction and states | Actual Chromium completed all six screens on both ordinary and clock-change origins. Verified shared path/UTC selections, signed negative-price settlement, all 15 strike/weight combinations, manual/frozen separation, invariant benchmark, deep links, refresh and back/forward. Loading, missing, stale, excluded, eligible-but-unbundled, corrupted and unsupported-version states were exercised. [Browser checks](qualification/browser-results.json) |
| Responsive and accessible use | Desktop at 1,360 × 900, phone widths 390 and 320, keyboard selection, reduced motion and exact-value tables passed. Native browser zoom of 200% reduced the 1,360-pixel viewport to 680 CSS pixels. All six screens reflowed without document-level horizontal overflow. [Keyboard results](qualification/keyboard-results.json) · [Native zoom evidence](qualification/native-zoom.json) |
| Packaging | Reopened the deterministic 13-file ZIP, compared all bytes with the public allowlist and checked its SHA-256 inventory. Both standalone editions completed all six screens with zero HTTP requests. The independent worker rebuilt the same public distribution and tested native zoom on its extracted ZIP. Incremental spend £0. |

The resumed run used a separate checkout and an ephemeral browser worker with egress disabled before the authorised replay was loaded. On 1 November 2025, moving the preview from 80% to 51% changed the displayed simulated mean from £138,029 to £139,297/day and expected shortfall of loss from −£114,063 to −£80,826/day. The registered hedge, its three metrics and the entire five-row historical table matched their pre-interaction values. The keyboard check inspected the navigation landmark with the mobile menu open and the content landmarks after section selection.

## CTO evidence-link repair · 4 December 2026

At the reviewed head `79761edf67e3b0519cbd3c98e0d93fee63384067`, the WINDFOR model link opened the Phase 3 neural entry approval. Its SHA-256 was correct for that file. Forecast → Evidence now opens the Phase 2S permit for the two registered conventional baseline fits. The signed approval covers validation and independent reproduction with sealed test targets. The conventional score summary records 90 validation days. Benchmarks → Evidence opens the same five-policy Phase 4 holdout aggregate. The neural entry and neural validation results each have their own source label. [Fit permit](../january-qualification/2026-12-02/fit-permit.json) · [Signed approval receipt](../january-qualification/2026-12-02/approval.json) · [Conventional validation](../january-qualification/2026-12-02/baseline-validation.json) · [Neural validation](../phase-3/validation.json)

| SHA-256 commitment | Reviewed edition | Repaired edition |
|---|---|---|
| Model source | `e531bb13daafadd74d76dafb62aad72fdbf323940eed9baef6261df7d2ce2bda` | `9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87` |
| Public catalogue | `71ab5dc7c81f46ca621f6e986bac529f6b67923215511db8cf6f6540cf3a56f6` | `a7e8d0c98c22b7e1cfbe09ef07d326f804bec8fec6c86a1727149cb6f3b450e7` |
| Authorised catalogue | `966773ca5d0c86c9684e1f1eaaabc042e14595ce0e66aacd48d69f0d785f413e` | `3db7daaf6b92849097b2d28032ef78066e8cded36b547295b73dc49cfd46250d` |

Each edition was regenerated twice from its reviewed replay. The four day files and metrics file matched the original bytes, the eligible calendar matched across all 365 dates, and the Elexon source and licence records matched. The public edition contains zero individual paths. The authorised edition retains its eight local paths. The repair performed zero fits, target joins and scoring events. The signed Phase 4 verifier passed. The public 13-file package matched the independent worker build byte for byte. The export receipt includes the full HTML, ZIP and private standalone digests. [Export verification](export/verification.json) · [Distribution inventory](preview/inventory.json)

Pinned Chromium 147.0.7727.15 passed 25 browser check groups, six keyboard routes and native 200% zoom on all six screens. The public standalone opened the three live GitHub destinations. With egress disabled, the worker followed the same links in the static and standalone versions of both editions using the cited file bytes from the frozen revision. All ten research file hashes were checked against their immutable GitHub blobs. Of the ten public screenshots, only the Evidence screen changed. The updated video follows both repaired traces. [Browser results](qualification/browser-results.json) · [Semantic regression](../../tests/test_journal_provenance.py)

The rebuilt static ZIP is available on the authorised workstation. Automatic approval review blocked its GitHub upload over possible private replay and holdout disclosure. The public verifier counted zero individual paths, and the ZIP matched all 13 files in the public inventory. Rebuild it with the commands below and check SHA-256 `941886897aad45a06a054249ebfd6fbf5504abe37321545898ddd6e7a699e3a7`. The review branch includes the inputs, standalone public HTML and inventory. The original reviewed ZIP remains at the preceding Phase 5 revision.

## Screenshots

All ten screenshots and the continuous 16-second walkthrough (960 × 668) were captured from the public edition. Playback was checked across all six sections, including the 51% manual preview. Exact historical values, restricted states and modelled quantities retain their labels in the interface.

| | Desktop | Mobile |
|---|---|---|
| Overview | [1,360 px](qualification/screens/desktop-overview.webp) | [390 px](qualification/screens/390-overview.webp) · [320 px](qualification/screens/320-overview.webp) |
| Forecast | [Generation distribution](qualification/screens/desktop-forecast.webp) | |
| Scenarios | [Aligned public summaries and access state](qualification/screens/desktop-scenarios.webp) | |
| Decision | [Hedge grid and frozen policy](qualification/screens/desktop-decision.webp) | [390 px](qualification/screens/390-decision.webp) · [320 px](qualification/screens/320-decision.webp) |
| Benchmarks | [Common-day comparison](qualification/screens/desktop-benchmarks.webp) | |
| Evidence | [Provenance and commitments](qualification/screens/desktop-evidence.webp) | |

## Reproduction and bounds

Run from the repository root. Set `ISOBAR_LOCAL_DATA` to the authorised data directory if it lives in a separate checkout. The temporary directory keeps the committed distribution intact.

```sh
set -e
q=docs/phase-5
review_dir=$(mktemp -d)
local_data=${ISOBAR_LOCAL_DATA:-var/private-runs/phase5/provenance-repair/data}
OPENBLAS_NUM_THREADS=1 PYTHONPATH=src python3 -m unittest discover -s tests
sh docs/phase-4/verify-phase4.sh
python3 "$q/export/verify.py" --data "$q/site/data" --access public
python3 "$q/export/verify.py" --data "$local_data" --access local
python3 "$q/package.py" package --output "$review_dir/preview"
cmp "$q/preview/inventory.json" "$review_dir/preview/inventory.json"
cmp "$q/preview/Decision-Journal.html" "$review_dir/preview/Decision-Journal.html"
python3 -m zipfile -e "$review_dir/preview/ISOBAR-Phase-5-static.zip" "$review_dir/site"
python3 "$q/qualification/browser.py" --private-data "$local_data" --output "$review_dir/browser"
python3 "$q/qualification/keyboard.py" --html "$review_dir/preview/Decision-Journal.html" --out "$review_dir/keyboard-results.json"
python3 "$q/qualification/native_zoom.py" --site "$review_dir/site" --out "$review_dir/native-zoom.json"
# Verify the live links on the public HTML on a network-enabled runner.
python3 "$q/qualification/evidence_links.py" --public-html "$review_dir/preview/Decision-Journal.html"
```

Packaging uses the Python standard library. The numerical exporter uses frozen Python, NumPy and SciPy dependencies. Browser qualification used Playwright 1.59.0 and Chromium 147.0.7727.15, with Pillow 13.0.0 for screenshots. A browser-capable runner needs the matching Playwright Chromium, headless shell and bundled video encoder (`python3 -m playwright install chromium`). Source tracing requires the verified private forecast and decision archives described in the [export guide](export/README.md).

The public four-date selection preserves both clock changes while keeping the offline file compact. Other eligible dates are distinguishable from exclusions and can be exported from the approved private artifacts. The signed negative-price check exercised a previously simulated scenario on the authorised worker. The public recording shows the Scenarios screen with its access restriction. The realised benchmark uses the historical snapshot, whose exact final indicative price revision has unproved availability at training time. Human screen-reader and cross-browser usability remain unmeasured. Local loopback binding was restricted in the managed workstation shell. The offline previews work without a listening port, and actual HTTP qualification ran on isolated loopback workers.

**CEO Action** — None required. Phase 6 publication remains subject to review.
