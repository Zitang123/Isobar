"""Replay private receipts into a rights-limited public structure (no target vectors)."""

from collections import Counter
from datetime import datetime, timedelta, UTC

from .acquire import reopen
from .calendar import slots
from .sources import decode, rows


def probe_report(root, snapshot, plan):
    summaries = {}
    for key, spec in plan["requests"].items():
        entry, body = reopen(root, snapshot, key, spec)
        records = []
        errors = Counter()
        for _, out, issues in decode(spec, entry, body):
            records.extend(out)
            errors.update(issues)
        ds = spec["dataset"]
        first_var = {
            "forecast": "F",
            "wind": "A",
            "price": "P",
            "price-summary": "P",
            "windfor": "X",
        }[ds]
        primary = [r for r in records if r.variable == first_var]
        keys = {r.delivery for r in primary}
        report = {
            **entry,
            "rows": len(rows(spec, body)),
            "decoded_primary_rows": len(primary),
            "unique_utc": len(keys),
            "first_key": min(keys).isoformat() if keys else None,
            "last_key": max(keys).isoformat() if keys else None,
            "rejections": dict(errors),
            "returned_order_is_chronological": [r.delivery for r in primary]
            == sorted(r.delivery for r in primary),
        }
        if ds == "forecast":
            import json

            report["provider_reported_total"] = json.loads(body)["result"]["total"]
            report["issued_literals"] = sorted({r.issue_literal for r in primary})
            report["public_release_proven_count"] = 0
            report["whole_settlement_day_keys"] = bool(primary) and keys == set(
                slots(primary[0].day)
            )
            # A conservative test: even interpreting an unzoned field as BST (UTC+1)
            # leaves it later than the prior-day cutoff in these counterexamples.
            from .calendar import cutoff

            report["definitely_late_issues"] = sum(
                (
                    r.issue_utc
                    or (
                        datetime.fromisoformat(r.issue_literal).replace(tzinfo=UTC)
                        - timedelta(hours=1)
                    )
                )
                > cutoff(r.day)
                for r in primary
            )
        if key in ("outturn", "price", "summary", "windfor_wide"):
            report["sample_vintages"] = [
                {
                    "publish_utc": r.release.isoformat() if r.release else None,
                    "calculation_created_utc": r.revision.isoformat()
                    if r.revision
                    else None,
                }
                for r in primary
                if r.delivery.isoformat() == "2025-01-15T00:00:00+00:00"
            ]
        summaries[key] = report
    return {
        "schema": "isobar.bounded-preflight/1",
        "snapshot": snapshot,
        "bulk_acquired": False,
        "qualified_intervals": 0,
        "rows_are_probe_counts_not_archive_coverage": True,
        "probes": summaries,
    }


def feature_audit(root, snapshot, plan):
    """Run the production selectors on available preflight parents. No inferred proofs."""
    from .catalog import Catalogue
    from .features import build_lag_bank, evaluate_day
    from .calendar import instant

    cat = Catalogue()
    dates = set()
    latest = None
    selected_sources = ("forecast", "wind", "price")
    scopes = []  # No effective-dated compatible crosswalk was obtained in preflight.
    for key, spec in plan["requests"].items():
        entry, body = reopen(root, snapshot, key, spec)
        when = instant(entry["retrieved_utc"])
        latest = max(latest, when) if latest else when
        if spec["dataset"] not in selected_sources:
            continue
        for _, records, _ in decode(spec, entry, body):
            for record in records:
                cat.add(record)
                dates.add(record.day)
    by_day = {}
    for day in sorted(dates):
        lag_bank = build_lag_bank(cat, scopes, day, latest)
        mask, _, counts, rejections = evaluate_day(day, cat, scopes, latest, lag_bank)
        by_day[str(day)] = {
            "expected": len(slots(day)),
            "jointly_qualified_slots": len(mask.eligible_utc),
            "reason_counts_overlapping": counts,
            "observed_utc_keys": {
                v: len(
                    {
                        t
                        for _, var, t in cat.entries
                        if var == v and t in set(slots(day))
                    }
                )
                for v in ("F", "Q", "A", "P")
            },
            "excluded_keys": len(rejections),
        }
    return {
        "schema": "isobar.probe-feature-audit/1",
        "status": "BLOCKED",
        "scope": "Bounded receipts only; calendar denominators are complete even for probes that requested only a few rows.",
        "snapshotted_utc": latest.isoformat(),
        "qualified_population_mappings": 0,
        "approved_historical_release_or_vintage_histories": 0,
        "days": by_day,
    }
