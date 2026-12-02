"""Auditor-only v1.2 qualification. Run from the project root; outputs belong in private storage."""

from __future__ import annotations

import argparse
import json
import os
import platform
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import TZPATH

from isobar.acquire import once
from isobar.calendar import instant, slots
from isobar.freeze import _stamp, canonical_bytes, sha256
from isobar.recovery_acquire import SOURCES, plan, receipt_path, reopen
from isobar.recovery_freeze import SAFE_MODELSIDE
from isobar.signal_acquire import (
    audit_requests,
    forecast_budget,
    pilot_plan,
    validate_capture,
)
from isobar.signal_data import (
    audit_pilot,
    blind_day,
    feature_lineage,
    map_day,
    native_day,
    project,
)
from isobar.signal_freeze import PROTOCOL_SHA, search_signal_windows, signal_freeze

BASE = "b7efa7d8564e6357d87e66dcaa0b180a6b453588"
DOC = Path("docs/phase-2s")
ONE_DAY = timedelta(days=1)


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    once(path, canonical_bytes(value))
    return str(path)


def digest(path):
    return sha256(Path(path).read_bytes())


def load_archive(store, requests, closed):
    objects = {}
    hashes = {s: [] for s in SOURCES}
    stats = {s: Counter() for s in SOURCES}
    for req in requests:
        rec, body = reopen(store, req)
        src = req["source"]
        if instant(rec["retrieved_utc"]) > closed:
            raise ValueError("receipt after snapshot close")
        if rec["capture"] == "http_body" and rec["http_status"] != 200:
            raise ValueError("non-successful HTTP receipt")
        path = receipt_path(store, req)
        fingerprint = digest(path)
        hashes[src].append(fingerprint)
        objects[fingerprint] = str(path)
        objects[rec["sha256"]] = str(store / "objects" / rec["sha256"])
        stats[src].update(requests=1, rows=rec["rows"], bytes=len(body))
        stats[src][rec["capture"]] += 1
    return objects, hashes, stats


def transport_check(store, old, closed, requests):
    start, end = (
        read(store / "measurements" / ("http-" + k + ".json")) for k in ("start", "end")
    )
    records = audit_requests(store, pilot_plan())
    validate_capture("http", instant(start["utc"]), instant(end["utc"]), records)
    seconds = (instant(end["utc"]) - instant(start["utc"])).total_seconds()
    if abs(seconds - end["elapsed_seconds"]) > 0.001 or end["receipts"] != records:
        raise ValueError("pilot receipts or clock mismatch")
    registered_pilot = {r["id"] for r in pilot_plan()}
    missing = sum(
        r["id"] not in registered_pilot and not receipt_path(old, r).exists()
        for r in requests
    )
    forecast = forecast_budget(seconds, len(records), missing)
    replay = audit_pilot(store, old)
    clock = read(store / "sessions" / "bulk.json")
    wall = (closed - instant(clock["opened_utc"])).total_seconds()
    if (
        forecast > 5400
        or not replay["complete"]
        or not 0 < wall <= clock["limit_seconds"] <= 5400
    ):
        raise ValueError("transport evidence failed")
    return dict(
        pilot_seconds=seconds,
        pilot_requests=len(records),
        pilot_remaining=missing,
        pilot_projection_seconds=forecast,
        pilot_replay=replay,
        bulk_clock=clock,
        archive_closed_utc=_stamp(closed),
        bulk_elapsed_seconds=wall,
    )


def clock_evidence():
    for base in TZPATH:
        f = Path(base) / "Europe/London"
        if f.is_file():
            return "Europe/London TZif SHA-256 " + digest(f)
    raise ValueError("missing timezone file")


def donor_support(search):
    cal = set(map(date.fromisoformat, search["eligible_days"]["calibration"]))
    horizons = {
        len(slots(date.fromisoformat(d))) for d in search["eligible_days"]["validation"]
    }
    result = {}
    for h in sorted(horizons):
        exact = sum(len(slots(d)) == h for d in cal)
        legal = sum(len(slots(d)) >= h or d + ONE_DAY in cal for d in cal)
        selected = exact if exact >= 100 else legal
        result[str(h)] = {
            "exact": exact,
            "legal_contiguous": legal,
            "selected": selected,
            "fallback": exact < 100,
            "pass": selected >= 100,
        }
    return result


def prepare(store, old, out, closed):
    out.mkdir(parents=True, exist_ok=True)
    requests = plan(True)
    dates = sorted(
        {date.fromisoformat(r["first"]) for r in requests if r["source"] == "DISEBSP"}
    )
    transport = transport_check(store, old, closed, requests)
    objects, receipt_hashes, inventory = load_archive(store, requests, closed)
    parents = {
        "brief": "docs/briefs/PHASE-2S-ENGINEER.md",
        "exposures": str(DOC / "exposures.json"),
        "dependency_lock": "pyproject.toml",
        "objects": objects,
    }

    def save(name, data):
        p = write(out / (name + ".json"), data)
        objects[digest(p)] = p
        return p

    def parent(name, data):
        parents[name] = save(name, data)
        return digest(parents[name])

    def witness(name, data):
        return digest(save(name, data))

    raw_sha = parent(
        "raw_manifest",
        {
            "evidence_class": "real_provider_snapshot",
            "snapshot_utc": _stamp(closed),
            "coverage_start": str(dates[0]),
            "receipt_sha256": receipt_hashes,
        },
    )
    capture = witness("capture", transport)
    parent(
        "transport",
        {
            "status": "PASS",
            "archive_complete": True,
            "elapsed_seconds": transport["bulk_elapsed_seconds"],
            "remaining_required_requests": 0,
            "pilot_verified": True,
            "evidence_refs": [capture, raw_sha],
        },
    )
    lineage = {}
    flags = []
    anomalies = {s: Counter() for s in SOURCES}
    overview = []
    for d in dates:
        n, issues = native_day(d, store, requests)
        rows = map_day(d, n)
        mask = blind_day(d, rows)
        flags.append(mask)
        if rows:
            lines = feature_lineage(rows)
            for line, row in zip(lines, rows):
                line[3] = _stamp(row[2].version)
            lineage[str(d)] = lines
        for s in SOURCES:
            anomalies[s].update(issues[s])
        overview.append(
            {
                "day": str(d),
                "expected": len(slots(d)),
                "joint": len(rows),
                "offset_0": sum(x[1] == 0 for x in rows),
                "offset_30": sum(x[1] == 30 for x in rows),
                "admitted_native": {s: len(n[s]) for s in SOURCES},
                "issues": issues,
            }
        )
    exposures = list(
        map(
            date.fromisoformat,
            read(Path(parents["exposures"]))["outcome_exposed_dates"],
        )
    )
    search = search_signal_windows(
        flags, snapshot_utc=closed, exposed_days=exposures, coverage_start=dates[0]
    )
    # The maturity horizon advances with the real clock. Never backdate a snapshot to make the archive match.
    coverage_complete = search["mature_calendar_end"] == str(dates[-1])
    save("search", search)
    parent(
        "audit_calendar",
        {
            "coverage_start": str(dates[0]),
            "snapshot_utc": _stamp(closed),
            "days": [f.record() for f in flags],
            "search": search,
        },
    )
    trace = witness("lineage", lineage)
    feature_witness = witness("coordinate-summary", overview)
    parent(
        "features",
        {
            "status": "PASS",
            "evidence_refs": [trace, feature_witness],
            "offset_lineage_sha256": trace,
            "feature_families": ["WINDFOR", "calendar", "horizon", "offset_minutes"],
            "mapping": "floor_hour_utc",
            "no_target_lags": True,
            "provider_interval_claim": False,
        },
    )
    rights = Path("docs/phase-2r/source-policy.json")
    if (
        digest(rights)
        != "045f09f1bd7f7c45463ce213d387f7b7591d6f2fb7c2e4fb756dd6c3fbb82b45"
    ):
        raise ValueError("source rights parent changed")
    objects[digest(rights)] = str(rights)
    policy = read(rights)["rights"]
    if policy["private_research_allowed"] is not True or set(policy["sources"]) != set(
        SOURCES
    ):
        raise ValueError("research rights unqualified")
    parent(
        "rights",
        {
            "status": "PASS",
            "evidence_refs": [digest(rights)],
            "sources": list(SOURCES),
            "private_research_allowed": True,
            "scope": policy["scope"],
        },
    )
    parent(
        "implementation",
        {
            "code_commit": BASE,
            "dependency_lock_sha256": digest(parents["dependency_lock"]),
            "audit_script_sha256": digest(__file__),
        },
    )
    summary = {
        "raw_manifest_sha256": raw_sha,
        "mature_end_matches_plan": coverage_complete,
        "source_inventory": inventory,
        "eligible_coordinates_sha256": feature_witness,
        "source_issues": anomalies,
        "snapshot_utc": _stamp(closed),
        "scope": "retrospective snapshot",
        "test_outcome_exports": 0,
        "test_scoring_events": 0,
        "capture_sha256": capture,
        "search_sha256": digest(out / "search.json"),
        "status": search["status"],
        "joint_slots": sum(x["joint"] for x in overview),
        "calendar_expected_slots": sum(x["expected"] for x in overview),
        "offset_0": sum(x["offset_0"] for x in overview),
        "offset_30": sum(x["offset_30"] for x in overview),
        "complete_days": sum(x["joint"] == x["expected"] for x in overview),
        "candidate_days": len(dates),
        "dst": [x for x in overview if x["expected"] != 48],
        "excluded_days": [x for x in overview if x["joint"] != x["expected"]],
    }
    metadata = {
        "run_id": "january-20261202",
        "implementer": "ISOBAR lead engineering agent",
        "python": platform.python_version(),
        "tzdb": clock_evidence(),
        "protocol_sha256": PROTOCOL_SHA,
    }
    if search["status"] == "PASS" and coverage_complete:
        support = donor_support(search)
        summary["donor_capacity"] = support
        if all(x["pass"] for x in support.values()):
            sources = {}
            for split in SAFE_MODELSIDE:
                projection = []
                for label in search["eligible_days"][split]:
                    d = date.fromisoformat(label)
                    n, _ = native_day(d, store, requests)
                    matched = map_day(d, n)
                    row = project(d, matched, split)
                    row["publish_utc"] = [_stamp(r[2].version) for r in matched]
                    row["target_version_utc"] = [
                        [_stamp(r[3].version), _stamp(r[4].version)] for r in matched
                    ]
                    projection.append(row)
                sources[split] = write(
                    out / "projections" / (split + ".json"), projection
                )
            parents["projections"] = sources
            parent(
                "model_inputs",
                {
                    "projection_sha256": {s: digest(p) for s, p in sources.items()},
                    "ordered_utc_key_sha256": search["ordered_utc_key_sha256"],
                },
            )
            access = witness(
                "access-log",
                {
                    "modelled_splits": list(SAFE_MODELSIDE),
                    "raw_in_model_directory": False,
                    "only_three_outputs_at_release": True,
                    "projected_dates": search["eligible_days"] | {"test": []},
                },
            )
            parent(
                "test_access",
                {
                    "status": "PASS",
                    "evidence_refs": [access],
                    "test_target_joins": 0,
                    "modeller_can_read_test_targets": False,
                    "test_range": search["boundaries"]["test"],
                },
            )
    save("review-summary", summary)
    config = dict(
        protocol_path=str(DOC / "protocol.json"), parents=parents, metadata=metadata
    )
    write(out / "bundle.json", config)
    candidate = signal_freeze(search=search, **config)
    write(out / "candidate.json", candidate)
    print(
        json.dumps(
            {
                "selected_tier": search["selected_tier"],
                "candidate_sha256": candidate["candidate_sha256"],
                "status": summary["status"],
                "issues": candidate["issues"],
            }
        )
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--store", required=True, type=Path)
    p.add_argument("--old", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument(
        "--closed-utc",
        required=True,
        help="actual bulk completion timestamp recorded on acquisition host",
    )
    a = p.parse_args()
    os.umask(0o077)
    if not a.out.resolve().is_relative_to(Path("var/private-runs").resolve()):
        p.error("audit bundle requires private storage")
    prepare(a.store, a.old, a.out, instant(a.closed_utc))


if __name__ == "__main__":
    main()
