"""Independent reviewer: disjoint reconstruction of stage counts and selected raw versions.

The private approval key stays with the reviewer. No command here creates or signs an approval.
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from isobar.acquire import encode, once
from isobar.calendar import LONDON, STEP, cutoff, instant, slots
from isobar.freeze import canonical_bytes, sha256
from isobar.recovery_acquire import SOURCES, plan, reopen
from isobar.signal_freeze import SEALED, verify_signal_freeze

DAY = timedelta(days=1)


def read(path):
    return json.loads(path.read_bytes())


def dates(a, b):
    return [a + k * DAY for k in range((b - a).days + 1)]


def independent_counts(search, records):
    """Count the actual admissible keys directly, independently of the search's bisect and stage counters."""
    for attempt in search["attempts"]:
        for role, official in attempt["blocks"].items():
            bounds = attempt["ranges"][role]
            if bounds is None:
                continue
            days = dates(*(date.fromisoformat(v) for v in bounds))
            if role in ("fit", "calibration"):
                next_role = "calibration" if role == "fit" else "validation"
                clock = cutoff(date.fromisoformat(attempt["ranges"][next_role][0]))
            else:
                clock = instant(search["snapshot_utc"])
            count = matched = longest = gap = streak = maxgap = 0
            complete = []
            for d in days:
                keys = slots(d)
                versions = records.get(str(d), {})
                n = 0
                for t, g, p in zip(
                    versions.get("eligible_utc", []),
                    versions.get("wind_version_utc", []),
                    versions.get("price_version_utc", []),
                    strict=True,
                ):
                    if (
                        g
                        and p
                        and instant(t) + STEP
                        <= min(instant(g), instant(p))
                        <= max(instant(g), instant(p))
                        <= clock
                    ):
                        n += 1
                count += len(keys)
                matched += n
                if n == len(keys):
                    complete.append(str(d))
                    streak += 1
                    gap = 0
                else:
                    gap += 1
                    streak = 0
                longest = max(streak, longest)
                maxgap = max(maxgap, gap)
            observed = (len(days), len(complete), count, matched, longest, maxgap)
            expected = tuple(
                official[k]
                for k in (
                    "calendar_days",
                    "complete_days",
                    "expected_slots",
                    "matched_slots",
                    "longest_complete_run",
                    "maximum_gap",
                )
            )
            if observed != expected or clock != instant(official["version_cutoff_utc"]):
                raise ValueError("independent stage counts differ")
            if not attempt["reasons"] and (
                complete != search["eligible_days"][role]
                or (role == "test" and set(complete) & set(search["exposed_days"]))
            ):
                raise ValueError("selected dates or exposure intersection differ")


def verify_traces(store, lineage, records):
    """For each clock change and a seeded sample of days, reselect native winners directly from JSON."""
    plan_rows = plan(True)
    ranked = sorted(
        lineage, key=lambda d: sha256(("isobar/january/1729/" + d).encode())
    )
    days = sorted(
        set(ranked[:20])
        | {s for s in ranked if len(slots(date.fromisoformat(s))) != 48}
        | {s for s in ("2024-05-30", "2024-05-31", "2024-06-01") if s in lineage}
    )
    results = {}
    for label in days:
        d = date.fromisoformat(label)
        traces = sorted(
            lineage[label],
            key=lambda f: sha256(("isobar/lineage/1729/" + f[0]).encode()),
        )
        if not traces:
            raise ValueError("empty trace")
        rows_by_source = {}
        for s in SOURCES:
            (req,) = [
                r
                for r in plan_rows
                if r["source"] == s and r["first"] <= label <= r["last"]
            ]
            receipt, body = reopen(store, req)
            rows_by_source[s] = receipt, json.loads(body)["data"]
        proofs = []
        for offset in (0, 30):
            trace = next((q for q in traces if q[2] == offset), None)
            if trace is None:
                continue
            t, h, off, pub, rowhash, bodyhash, pos = trace
            ts = instant(t)
            if (
                off != ts.minute
                or instant(h) != ts.replace(minute=0)
                or ts.astimezone(LONDON).date() != d
            ):
                raise ValueError("clock or offset trace disagrees")
            for s, (receipt, rows) in rows_by_source.items():
                forecast = s == "WINDFOR"
                key = instant(h) if forecast else ts
                vcol = "createdDateTime" if s == "DISEBSP" else "publishTime"
                possible = [
                    (instant(r[vcol]), i, r)
                    for i, r in enumerate(rows)
                    if instant(r["startTime"]) == key
                    and (not forecast or instant(r[vcol]) <= cutoff(d))
                ]
                newest = max(v for v, _, _ in possible)
                winners = [(i, b) for v, i, b in possible if v == newest]
                i, b = winners[0]
                if any(other != b for _, other in winners) or newest > instant(
                    receipt["retrieved_utc"]
                ):
                    raise ValueError("conflicting winner or impossible clock")
                if forecast:
                    if [instant(pub), rowhash, bodyhash, pos] != [
                        newest,
                        sha256(encode(b)),
                        receipt["sha256"],
                        i,
                    ]:
                        raise ValueError("seeded forecast provenance differs")
                else:
                    expected_col = (
                        "price_version_utc" if s == "DISEBSP" else "wind_version_utc"
                    )
                    rec = records[label]
                    j = rec["eligible_utc"].index(t)
                    if (
                        newest != instant(rec[expected_col][j])
                        or b["settlementDate"] != label
                        or b["settlementPeriod"] != slots(d).index(ts) + 1
                    ):
                        raise ValueError(
                            "seeded target version or official coordinate differs"
                        )
            proofs.append(sha256(canonical_bytes(trace)))
        results[label] = proofs
    return results


def audit(store, bundle):
    c = read(bundle / "bundle.json")
    search = read(bundle / "search.json")
    records = {
        row["day"]: row for row in read(Path(c["parents"]["audit_calendar"]))["days"]
    }
    f = read(Path(c["parents"]["features"]))
    lineage = read(Path(c["parents"]["objects"][f["offset_lineage_sha256"]]))
    independent_counts(search, records)
    traced = verify_traces(store, lineage, records)
    out = {
        "scope": "independent computational review",
        "all_window_counts_reconstructed": len(search["attempts"]),
        "checked_latest_version_claims_by_seeded_date": traced,
        "sampled_day_count": len(traced),
        "terminal_status": search["status"],
        "test_outcomes_returned_to_modeller": 0,
    }
    once(bundle / "independent-checks.json", canonical_bytes(out))
    print(
        json.dumps(
            {
                k: v
                for k, v in out.items()
                if k != "checked_latest_version_claims_by_seeded_date"
            }
        )
    )


def verify_signed(bundle, approval, sig, allowed, approval_hash, allowed_hash):
    c = read(bundle / "bundle.json")
    search = read(bundle / "search.json")
    permit = read(bundle / "permit.json")
    if permit["state"] != SEALED:
        raise ValueError("absent positive fit permit")
    return verify_signal_freeze(
        permit,
        search=search,
        **c,
        approval=approval,
        signature=sig,
        trusted_signers=allowed,
        trusted_signers_sha256=allowed_hash,
        trusted_approval_sha256=approval_hash,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args()
    audit(args.store, args.bundle)
