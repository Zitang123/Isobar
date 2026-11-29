# ISOBAR engineering instructions

ISOBAR is a computational energy-risk research project. Start by reading README.md, docs/PHASE-0.md, docs/ROADMAP.md and docs/DESIGN.md. Do not implement application code until Phase 1 technical and visual designs are approved. The CTO prepares evidence and engineering briefs; the lead engineer executes authorised implementation.

- Git: inspect status/root before edits; use zitang/<task> branches after initial main bootstrap. Keep author name Zitang and the owner's verified GitHub email; no AI co-author trailers. Do not rewrite shared history or force-push. The CEO has authorised committing and pushing every coherent completed change to GitHub. Inspect diffs and stage named files; verify the remote commit and author. Merge only when separately authorised, except the initial main bootstrap and routine approved documentation changes. If local Git is blocked, report the exact blocker; never invent a successful push. No fabricated human verification.
- Budget: £0 incremental spend; no paid APIs, required trials or automatic conversions. Prefer local CPU and public data.
- Research: distinguish documentation, observed samples, fixtures, simulations, and held-out results. Preserve source URLs, retrieval time, raw hashes, units, issue/availability time, schema and attribution. Never place secrets or unlicensed datasets in public Git.
- Prevent leakage: chronological splits and as-of cutoff; no target/future prices, post-delivery weather observations, future wind actuals, or revised data as inputs unless demonstrably known by cutoff. Fit all preprocessing on training data. Never silently fill missing evidence.
- Validate accounting and units (MW versus MWh, signed imbalance, negative prices, daylight-saving days); compare neural forecasts with simple baselines and report negative outcomes.
- At most two independent subagents per work session, with clear file ownership and deliverables; integrate centrally and independently review. Do not recursively delegate. Stop at the agreed gate.
- Keep production backend and visual design separate from experimentation. For each phase, report verified behaviour, limitations, reproducible commands and Git status.

- Every CTO handover ends with a concise CEO Action: the exact decision or action needed, or “None required”.
