# Six-day ISOBAR research sprint
29 November 2026 — Phase 0 feasibility. Monday 30 November is a buffer for evidence review and repository connection. Phase 1–6 are timeboxed, one per day. This is an ambitious prototype/research sprint, not a promise of statistically significant findings or commercial readiness.

| Date (London) | Phase | Deliverable and gate |
|---|---|---|
| Tue 1 Dec | 1 — Blueprint | Technical/mathematical specification, dataset and evaluation protocol, two high-fidelity visual directions and selected workflow; CEO approval before implementation. |
| Wed 2 Dec | 2 — Baseline | Reproducible data pipeline with coverage/leakage report, frozen temporal splits, persistence/seasonal and NESO-derived statistical baselines, initial correlated scenario simulator. |
| Thu 3 Dec | 3 — Neural | One modest probabilistic time-series model on identical splits; compare calibration/proper scoring, tail/dependence and compute, preserve failures. No model shopping on holdout. |
| Fri 4 Dec | 4 — Optimisation | Signed settlement accounting, Monte Carlo, expected revenue and loss CVaR frontier; compare constant, forecast-based and risk-adjusted strategies on untouched periods; report uncertainty and limitations. |
| Sat 5 Dec | 5 — Platform | Approved UI integrated with actual versioned experiment results; inspectable forecast/scenarios/decision/evidence. Public-demo-ready, offline replay labelled; browser QA. |
| Sun 6 Dec | 6 — Publication | Reproducible release, academic-style report, limitations, exact setup/run commands, data/model provenance, demo recording and public GitHub review. Release claims only after evidence. |

## CTO operating cadence
Daily morning session: inspect project state, prior handover and acceptance evidence. Use at most two independent subagents only when useful (e.g. mathematical and data reviewer; UI and technical design reviewer), assign bounded outputs and no overlapping files; merge findings centrally. Produce a self-contained lead-engineer execution brief with recommended available model/reasoning, scope, dependencies, run limits, checks, expected deliverables and stopping point; CEO forwards the implementation brief. Phase 1 is design only. Later sessions review the previous phase before issuing the next brief. Do not automatically build, merge or deploy implementation in CTO sessions. If a gate fails, issue a bounded repair brief, disclose impact and reduce optional scope; never fabricate results to hit the calendar.

£0 incremental runtime budget. Prioritise one honest end-to-end workflow over multiple models or decorative features. No required paid services. All times London. Scheduled sessions are target dates; execution depends on approval, actual environment access, and evidence.
