# ISOBAR V1 · Phase 1 handover
**1 December 2026 · Awaiting CTO review and CEO approval.**

The engineer recommends approving the historical 100 MW GB wind study and **Direction B, Decision journal**. Direction B keeps the contract assumption visible while the analyst moves from a forecast band to one paired wind/price path, the signed cashflow and its source. Direction A gives experienced analysts a denser overview. Both are rendered using exactly the same illustrative case.

## Review package

| Open | Decision it supports |
|---|---|
| [Two visual directions](mockups/directions.jpg) · [six desktop/mobile views, exception states and demo](VISUAL.md) | Select the visual workflow. Benchmarks deliberately show no ranks or performance. |
| [Technical blueprint](TECHNICAL.md) | Approve the physical and financial scope, architecture, zero-spend software choices and January migration contract. |
| [Research protocol](RESEARCH-PROTOCOL.md) · [freeze template](protocol-template.json) | Approve the primary real-only comparison, coverage gates, chronological freeze, signed loss convention and stopping rules. |
| [Independent Phase 0 recheck](PHASE-0-RECHECK.md) · [timestamped hashes and endpoints](checks/source-ledger.json) | Inspect what was observed, how it was joined and which historical qualifications remain open. |
| [Acceptance matrix and reproduction](ACCEPTANCE.md) | Trace every brief gate to its evidence and distinguish completed design checks from downstream tests. |

## Findings and observed checks

For 15 January 2025 SP1, NESO returned a 7,867 MW forecast with 22,052 MW national capacity. Elexon returned 6,462 MW and indicative SBP=SSP=£77/MWh. Creation/publication fields agreed with Phase 0. All 48 prices had equal SBP/SSP. Five April 2018 forecast timestamps postdated delivery. The NESO total row count rose by 96; that does not identify what changed. The direct source pages and precise timestamps are in the recheck.

The hand example independently returns a £2,500 imbalance debit and £125 gross revenue at the illustrative £70 contract price. The mockups use an entirely separate, constructed four-path fixture. Direct period sums and a closed-form calculation both give the same 51% hedge under the fixture's assumptions. This is an interface consistency check. There is no empirical forecast, trained checkpoint, backtest, validated profit, live prediction or human usability result.

| Actual command or action | Observed result |
|---|---|
| `git status --short --branch`, `git rev-parse --show-toplevel`, `git remote -v`, `git hash-object docs/briefs/PHASE-1-ENGINEER.md` | Main checkout initially at ddc896d, CTO brief matched GitHub blob 14b00ba4. Pre-existing local V2 roadmap and briefs left untouched. |
| Four bounded provider requests through the browser, JSON parsed and SHA-256 computed before field extraction | Four field checks passed. Returned lengths 2,822 / 2,606 / 43,409 / 190 bytes of displayed JSON. No historical bulk download. |
| `python3 docs/blueprint/checks/recheck_samples.py --from-dir /tmp/isobar-phase1-captured` | Exit 0. Four MATCH records. All observed hashes reproduced from private UTF-8 captures. The scratch path is session-specific; online reproduction is documented in the [source check](PHASE-0-RECHECK.md). |
| `python3 docs/blueprint/checks/check_math.py` | Exit 0. Seven settlement oracles, four bound rejections, three ES examples, three DST calendars/cutoffs and one flat-objective identity. |
| `python3 -m json.tool docs/blueprint/protocol-template.json >/dev/null` and the Python appendix in the [protocol](RESEARCH-PROTOCOL.md) | Exit 0. Independent exact arithmetic verified 16 ordered-tail/threshold ES identities and all 101 choices in a toy optimum. |
| `QT_QPA_PLATFORM=offscreen /opt/anaconda3/bin/python docs/blueprint/mockups/verify-exports.py --out /tmp/isobar-phase1-review` | Exit 0, Qt 6.11.0. 14 nonblank exports, 666 text elements passed canvas and same-baseline checks, three typefaces resolved. Lead engineer separately inspected the two alternatives, six desktop/narrow views and exceptions. |
| `python3 docs/blueprint/checks/check_blueprint.py` | Exit 0. 67 local document links resolved; Python syntax passed. Verified 14 exact fixture legends, two withheld benchmark tables, numerical reproduction from 101×4×48 period calculations, and key template constraints. |
| `git diff --cached --check 003b7053fdeff1255ee07f535fbac29c6a090434` and `git write-tree` in the isolated staging checkout | Initial 24-file artifact tree 4f680da96388073012e9a40950e5bd3133632013 matched the GitHub tree. Named files staged from the verified remote base. No previous project file changed. |

**Failures and repairs.** The search gateway could not open the parameterised market endpoints; a direct browser view returned the real JSON. Python networking failed DNS. An attempted private compressed export failed decompression; the original displayed responses were then exported and checked against all four hashes before replay. The direct Elexon general-licence page returned HTTP 403 to one reader; an indexed provider page and a separately opened BMRS-specific licence supplied the rights evidence. Static Chromium launch and the initial macOS image converter failed; final Qt raster checks passed. Browser interaction/accessibility validation of the implemented app is a later gate. Local `git ls-remote origin refs/heads/main refs/heads/zitang/phase-1-blueprint` failed DNS and `git switch -c zitang/phase-1-blueprint` could not create a ref in the read-only primary checkout. The authorised GitHub integration published the review branch. No permissions, credentials or shared history were changed.

## Git receipt

| Item | Verified value |
|---|---|
| Remote base at branch creation | [135b97ba64592a8a4e9bd51b8a9bf254a7857010](https://github.com/Zitang123/Isobar/commit/135b97ba64592a8a4e9bd51b8a9bf254a7857010), tree 003b7053fdeff1255ee07f535fbac29c6a090434 |
| Technical, evidence and rendered deliverables | [a9f0115cfad9116aadaf99189b38978c4ca55cd1](https://github.com/Zitang123/Isobar/commit/a9f0115cfad9116aadaf99189b38978c4ca55cd1), tree 4f680da96388073012e9a40950e5bd3133632013. Read back from the branch ref. |
| Review record | This handover, acceptance matrix and integrated checker form a follow-up commit on [zitang/phase-1-blueprint](https://github.com/Zitang123/Isobar/tree/zitang/phase-1-blueprint/docs/blueprint). Resolve the exact final hash from the [branch ref](https://api.github.com/repos/Zitang123/Isobar/git/ref/heads/zitang/phase-1-blueprint) or the final delivery message. The full hash of a commit cannot be embedded in its own contents. |
| Identity and integration | GitHub associated the technical commit with Zitang123 and the raw Git author was Zitang using his account-linked noreply address. Cryptographic signature status was unsigned. Remote main remained at the base after technical publication. No merge, deployment or release tag. The primary local checkout remains on main with untracked review files; remote branch is authoritative. |

For a connected checkout, the following are **reproduction commands** for the final branch receipt. The equivalent ref, commit, author and tree reads were performed through GitHub during the session.

```sh
git ls-remote origin refs/heads/main refs/heads/zitang/phase-1-blueprint
git fetch origin refs/heads/zitang/phase-1-blueprint:refs/remotes/origin/zitang/phase-1-blueprint
git log -2 --format='%H %T %an <%ae> %s' origin/zitang/phase-1-blueprint
git diff --name-status 135b97ba64592a8a4e9bd51b8a9bf254a7857010 origin/zitang/phase-1-blueprint
```

## Decision and open gates

1. **CTO** reviews the numerical experiment, admission rules, evidence and visual alternatives. No full historical source audit or fitted result exists yet.
2. **CEO** approves the protocol and modular architecture, then selects A or B. The recommended approval retains £70/MWh as an explicitly hypothetical K, £50/£90 sensitivities, 95% loss ES, λ=.25, a real-only primary arm and £0 incremental budget.
3. **After approval**, Phase 2 starts with data qualification. Historical release and revision proof, compatible wind populations/denominator, permitted export fields, and the real completeness/holdout gates must pass before fitting. A fallback with inadequate tail mass permits descriptive reporting only. If the required proofs fail, report the feasibility limit.

**CEO Action — after CTO review, approve the technical and evaluation blueprint and select Direction B, or specify the changes required.**
