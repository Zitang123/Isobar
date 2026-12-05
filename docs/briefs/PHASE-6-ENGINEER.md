# ISOBAR V1 Phase 6 engineer brief

## Entry decision · 5 December 2026

Phase 5 passes. GitHub main is `e719f61045000aa721f2a12d2d69af9042622115` and contains the exact tree of the repaired Decision Journal at `9b133f6392dac197ba6e6e524e565f1d772b3c79`. The existing Phase 6 candidate is `8363953435a303f9a7cb54feeec536aa24f6ce77` on `zitang/phase-6-publication`. Locally simulated integration produced the candidate tree exactly. Its delta from main contains only the README and three Phase 6 documents/scripts. Continue with this candidate for the 6 December release-readiness review. The engineer handoff below supports that review if a fresh runner check or a scoped correction is needed.

The 5 December CTO review ran 82 passing tests and the public Phase 2, 2R, 2S, 3 and 4 verifiers. The original December freeze still withholds fitting. The subsequent signed London dataset qualified 1,059 days for retrospective research, with 90 shared validation days. The neural candidate underperformed on wind and price CRPS. The single Phase 4 holdout used 365 common days and yielded neural minus WINDFOR utility of +£874.83/day, with a paired seven-day-block 95% interval of −£1,691.58 to +£3,092.18/day. Preserve the inconclusive result and WINDFOR reference.

The Phase 5 review confirmed unchanged frozen day files and metrics, 10 immutable research source hashes, all 10 screenshot hashes, and the corrected conventional fit permit. The public export had four dates, 192 half-hours, 1,212 grid rows, nine JSON resources and zero individual paths. The 13-file package rebuilt byte-for-byte. The current runner could not install Chromium due to HTTP 403. The recorded Chromium, accessibility and private replay checks are retained evidence bound to the reviewed export.

## Execution and acceptance

1. Read `AGENTS.md`, `docs/ROADMAP.md`, `docs/blueprint/CTO-REVIEW.md`, the Phase 3–5 handovers and `docs/phase-6/{REPORT,QUALIFICATION}.md`. Fetch and record both remote heads. Verify the Phase 5 tree and all frozen Phase 3–5 artifacts still match. Review any new delta before using it.
2. In a clean public-only checkout, use Python 3.13, NumPy 2.3.4, SciPy 1.17.1, OpenSSH and Playwright 1.59.0. Run `sh docs/phase-6/verify-public.sh "$(mktemp -d)"`. Require 82 tests, signature and ledger checks, five policies, three intervals, one historical scoring event, zero public individual paths, and exactly 13 rebuilt archive members. Compare the HTML digest `7d144f0f936610c7b971e248e704a50ad98ef183989492141b668927035dfdbd` and local ZIP digest `941886897aad45a06a054249ebfd6fbf5504abe37321545898ddd6e7a699e3a7`.
3. On the existing authorised Chromium runner, run `python docs/phase-5/qualification/evidence_links.py --public-html <build-dir>/Decision-Journal.html`. Check the conventional permit, five-policy aggregate, separately labelled neural validation and recorded walkthrough. Check that the report describes a retrospective study with chronologically split data and sealed targets until decisions were frozen. Preserve the uncertainty, price revision caveat, illustrative terms, Elexon attribution and limits of the national proxy.
4. Return the full reviewed SHA, exact commands and exit codes, package hashes, recorded versus rerun checks, and any release blocker. Amend the existing candidate only for a bounded documentation or verification defect. Use author Zitang with the verified GitHub email. Check the remote commit, author and tree after any push. Stop at the CTO release-readiness handoff.

## Limits

£0 incremental spend. Use the existing runner and frozen public outputs, up to four CPU threads, 4 GiB RSS and 45 minutes. Retry a transient tool or network failure once. Record any persistent failure with its command and missing input or exact error. Leave the static ZIP local and the authorised replay private. The review creates zero new model fits, archive downloads, target joins or scoring events. Formal release, tagging, hosting and announcements are outside this handoff.

## Copyable instruction

> Review the existing ISOBAR V1 Phase 6 candidate at `8363953435a303f9a7cb54feeec536aa24f6ce77` against main `e719f61045000aa721f2a12d2d69af9042622115`. Follow this brief to reproduce the public package, verify the source journeys on the existing Chromium runner, and return the exact gate evidence or named blocker to the CTO. Keep it within 45 minutes and £0 with one retry per transient failure. Stop at release-readiness review.
