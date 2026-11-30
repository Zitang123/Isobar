# ISOBAR V2 — final development and qualification programme
**Planning decision: 30 November 2026 | Target: 5–31 January 2027 | Programme owner: CTO / CEO approval at gates**

This is the January programme after the six-day December V1 research sprint, not December's Phase 2. Target a finished, independently reproducible, professionally presented risk analytics research platform, with evidence of readiness for a commercial pilot if obtainable. V2 is the final research version; no V3. No claim of perfection, validated trading performance, or production-grade suitability merely because a deadline has passed. Commercial validation depends on representative contracts, data, operating conditions and actual user feedback; if unavailable, ship a clearly scoped research-grade release and record the specific unmet commercial gate. Preserve V1 and its results before upgrading.

## Programme calendar (London)
| Dates | Workstream | Exit gate |
|---|---|---|
| Jan 5–7 | V1 audit and V2 frozen specification | Reproduce V1 at its exact revision; baseline results, dependencies, design, known limitations and defects recorded; scope, data, primary hypotheses, metrics, acceptance thresholds, resource budget and held-out evaluation protocol frozen before new experiments. |
| Jan 8–12 | Market, physics, and data qualification | Versioned real-data pipeline; availability/coverage, revisions and licensing audited; representative market/contract inputs verified or explicitly illustrative; site-level weather/power modelling only where defensible. All mathematical units, signs, physical constraints and settlement edge cases independently validated. |
| Jan 13–18 | Forecasting and scenario research | Compare statistical, own-trained probabilistic neural and eligible open-source/pretrained comparators on identical chronological splits. Calibrate distributions and joint temporal/cross-variable dependence; improve tail/stress realism. Run synthetic augmentation ablation only if justified. Freeze candidates and tuning before untouched final evaluation. |
| Jan 19–22 | Quantitative risk and decision engine | Verified signed cashflows, realistic contract assumptions, constrained stochastic optimisation, risk frontier, downside/tail estimates, independent analytical/numerical sanity checks; matched baseline strategy backtests and uncertainty intervals. Preserve negative/inconclusive results. |
| Jan 23–26 | Product and engineering hardening | Complete decision workflow, approved polished visual language, audit trail and export, robust error/empty/stale states, accessibility and responsive QA. Reproducible deployment/start/stop; dependency/security, recovery, performance and observability review. Begin rolling qualification/shadow checks earlier where possible. |
| Jan 27–30 | Independent release qualification | Reproduce from clean checkout, run full frozen real-data holdout exactly as specified and report all model outcomes; blind user workflow assessment where feasible, 30-day historical operational replay and at least 7 consecutive days of observed shadow operation if available. Record limitations, run failures and repairs. |
| Jan 31 | Final release decision and handover | Versioned V2 release candidate, complete technical guide, research report, public demo, Git evidence, operating instructions, evidence index and decision-ready release review. Release only within verified scope; commercial pilot readiness is a separate evidence gate. |

Dates are targets, not permission to skip a gate. Parallelise independent bounded tasks (maximum two specialist child agents per work session), not dependent scientific decisions. If a critical dependency slips, reduce optional breadth first and report an actual blocker; do not compress evidence or quietly use mock data.

## Minimum final acceptance standard
The CTO must define numerical tolerances, data coverage, evaluation sample size, risk appetite thresholds, compute limits and performance budgets after the V1 audit and **before** accessing final holdout outcomes. Report each gate as PASS, CONDITIONAL, FAIL or NOT APPLICABLE with evidence, not test counts alone.

| Gate | Required evidence |
|---|---|
| Data integrity | Audited source/licence/availability and revision lineage, immutable dataset hashes/split manifests, scope match, correct timezone/DST days and units; no future information in features, training, transforms or augmentation. Missingness/exclusions transparent, real held-out coverage sufficient for declared claims. |
| Mathematical correctness | Exact documented conventions; independent hand-calculation fixtures for generation, imbalance sign, negative prices, constraints and cashflow; numerical optimiser against an independent reference on small cases, convergence/feasibility and sensitivity checks. Explicit simplifications and what happens if assumptions fail. |
| Model validity | Pre-registered primary comparisons, seasonal/persistence/provider baselines, probabilistic scores, calibration/coverage, tail and dependence diagnostics and paired temporal uncertainty intervals. Real holdout only for headline results. Report all candidates and negative results; no unsupported claim of neural improvement. Pretrained contamination considered explicitly. |
| Financial decision quality | Same historical periods and information sets across strategies; honest known or illustrative contract prices; realised revenue/downside versus declared baselines with uncertainty, stress scenarios and failure regimes. No claim of exploitable profit from hypothetical quotes. |
| Operational reliability | Clean reproducible install and deterministic/pinned experiment replay within defined tolerances; test missing/stale/invalid sources, interrupted runs and recovery, repeatability, bounded resource usage, error logging, no silent fallback to synthetic or stale results. Critical workflow tested end-to-end; no known release-blocking defects. |
| Product quality | Actual browser QA on desktop and narrow viewport, keyboard, contrast and reduced motion, honest uncertainty and source visibility, clear decision/assumption states, accessible benchmark and evidence exports, walkthrough/recording using real qualified artifacts. |
| Independent validation | Reviewer reproduces key results from recorded data/code/config revisions; separately record any prospective shadow-run and user feedback. Do not substitute replay for live evidence or simulate customer validation. |
| Commercial pilot gate | Representative asset/contract and lawful data access, valid decision-time inputs, documented deployment and monitoring, meaningful user validation and risk/governance review. If any are missing, do not label as commercially validated or suitable for actual financial decisions. |

## Scope and research integrity
- Build on V1's versioned interfaces, source adapters, model/scenario/optimisation modules, evidence artifacts and design system. Preserve a reproducible V1 tag and exact comparison baseline; version any schema changes and provide fixture migration.
- Prefer defensible assumptions and models over complexity for its own sake. Evaluate maintained open-source packages and models with exact versions, licensing, compute and training provenance. Synthetic data is for fixtures/stress or controlled training augmentation; real held-out evaluation remains mandatory.
- £0 incremental spending by default; optional existing OpenAI API credits may be proposed only for a measurable benefit with explicit cap and CEO approval before use. No LLM dependency for numerical accounting, simulation or optimisation unless independently justified.
- No real trading, commercial promises, external outreach, paid commitments or publication beyond approved scope without CEO approval. Preserve source/experiment provenance and publish only permitted data and artifacts.

## Finish line and stopping rule
1. Complete the listed gates within the agreed V2 scope; any material failure requires a bounded repair or explicitly narrower release. Verify each repair against the frozen protocol and preserve the original result.
2. Stop feature development at the signed-off freeze; only fix release blockers during qualification. No infinite polishing, no model chasing, and no retuning on final test data.
3. Archive the final code/data manifests, model cards, research report, open-source attribution, release notes, operating guide and known limitations. Freeze the tested revision and tag only with CEO approval.
4. V2 closes the mathematics/quantitative research project. No further development phases are scheduled; only material defects or an explicit new CEO decision justify revisiting it.

**CEO decision on 5 January:** confirm audited V1 baseline; approve V2 frozen scope, budget, acceptance thresholds and release target. The CTO prepares one self-contained engineering brief per workstream, reviewed on evidence before advancing.

## Post-completion CEO reminder — separate commercial venture
**Trigger:** the actual V2 final release is approved and the research project is declared finished (not a calendar date). In that final handover, explicitly remind Zitang of his intention to investigate and build a separate commercial ISOBAR venture. Do not schedule or start this work now.

The commercial objective is entrepreneurship: a substantial product that solves validated customer problems, acquires paying customers and generates sustainable revenue. V2 research assets are a potential technical foundation, not proof of demand. The next decision is whether to authorise a business discovery programme covering target buyers and workflows, competing products, observable demand, willingness to pay, distribution, unit economics, procurement and market/regulatory constraints, and technical/commercial viability. Only after evidence and CEO approval should a commercial product scope, build plan or outreach begin. This is not V3 of the research project.
