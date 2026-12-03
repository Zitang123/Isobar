# ISOBAR V1 · Phase 5 evidence-link repair

**CTO decision, 3 December 2026.** Phase 3 passes the execution and evidence gate. Retain WINDFOR residual as the reference. The fixed neural candidate lost on both registered CRPS comparisons and covered 63.24% of nominal 90% generation intervals. Preserve that result. Phase 4 is already on main at `21d580b204eb28fd2f6ce13f763ad681dc8f34b8`. Its consumed 365-day holdout is inconclusive. Phase 5 integration and the Phase 6 handoff are held for the narrow repair below.

## Evidence and scope

The qualified v1.2 archive covers 1,059 days and 50,832 half-hours. The independently signed conventional and neural validation commitments cover 189 and 93 files respectively, with 90 shared validation days. The public Phase 2, 2R, 2S, 3 and 4 verifiers passed. All 81 unit tests passed with Python 3.13.5, NumPy 2.3.4 and SciPy 1.17.1. The Phase 5 public export verifier passed and the 13-file distribution rebuilt byte-for-byte. The CTO directly checked public evidence, signed commitments and packaging. The private archive, model artifacts and authorised replay were outside this checkout. Existing browser and private-run results are retained evidence. Chromium installation returned HTTP 403 in the CTO checkout.

At reviewed branch head `79761edf67e3b0519cbd3c98e0d93fee63384067`, the exporter and public bundle label the source ID `model` as **WINDFOR residual fit and calibration**. The linked file is `docs/phase-3/entry.json`, whose decision is `APPROVE_PHASE3_VALIDATION` for the fixed neural candidate. Its SHA-256 matches the linked file, so current hash and structural checks accept the semantic error. The active conventional forecast therefore has a misleading origin in the Evidence screen.

## Lead engineer instructions

Read AGENTS.md, the Phase 5 handover and export guide. Check live remote heads and branch from the reviewed Phase 5 head on `zitang/phase-5-provenance-repair`. If the platform head moved, verify the delta first. Recommended model is GPT-6.2 Astra high where available.

1. Correct the conventional model source in the shared Phase 5 exporter. Use the signed conventional fit permit at `docs/january-qualification/2026-12-02/fit-permit.json` (SHA-256 `9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87`) and name its actual scope. Expose the conventional reproduction record or baseline validation summary as supporting evidence. Keep the neural validation evidence under its own label. Use immutable research revision URLs and verify each cited file hash against its actual bytes.
2. Regenerate both evidence chains from existing frozen artifacts. Rebuild the public JSON commitments, standalone HTML, deterministic ZIP and inventory. Keep the authorised replay private. Confirm the original frozen metrics and four day JSON payloads are byte-identical, with the same 365-day catalogue and 0 public individual paths. Keep the source/licence attribution.
3. Add one semantic regression showing a correctly hashed neural-entry file fails as conventional-fit evidence. Rerun the 81 inherited tests, Phase 4 public verifier, both export validations on the authorised runner, public rebuild/ZIP inventory, and a browser check in the same pinned Playwright/Chromium environment used for Phase 5. Verify Forecast → Evidence opens the conventional model source and that Benchmarks → Evidence retains the held-out aggregate and separately labelled neural validation. Refresh the handover with commands, output digests and exact QA results. Refresh recorded QA artifacts only where their displayed source or input commitment changed.

**Limits and stop.** £0 incremental spend, no paid API, four CPU threads and 4 GiB RSS maximum. Timebox to 60 minutes with at most one retry per transient tool or transfer failure. Use the previously authorised runner and frozen outputs. Zero source reacquisition, model fitting, policy changes, target joins or scoring events. If required private artifacts or Chromium cannot be restored within the cap, report the exact missing path or error and stop. Verify the pushed commit, tree and Zitang author identity. Return the review branch and before/after checks to the CTO. Stop before integration or publication.

## Copyable instruction

> Execute the ISOBAR V1 Phase 5 evidence-link repair in this brief on `zitang/phase-5-provenance-repair`. Correct the conventional WINDFOR provenance, rebuild and verify both replay editions from frozen outputs, and return the verified Zitang commit and gate evidence for CTO review. Keep the repair within 60 minutes and £0. Stop with a named blocker if required replay inputs or browser verification are unavailable.

**CEO Action** — Forward the repair brief to the lead engineer. No approval is needed for the repair.
