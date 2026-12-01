"""Offline verification of the bounded, closed v1.2 study. Optional owner-only provider replay."""

import argparse
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from isobar.acquire import sha
from isobar.calendar import instant, slots
from isobar.freeze import canonical_bytes
from isobar.recovery_acquire import STORE as OLD, plan
from isobar.signal_acquire import (
    STORE,
    audit_requests,
    bulk_gate,
    forecast_budget,
    pilot_plan,
)
from isobar.signal_data import (
    audit_pilot,
    blind_day,
    feature_lineage,
    probe_days,
    target_lineage,
)
from isobar.signal_freeze import (
    require_signal_permit,
    search_signal_windows,
    signal_freeze,
)


DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[1]


def read(name):
    return json.loads((DOC / name).read_bytes())


def require(ok, why):
    if not ok:
        raise ValueError(why)


def hashes(objects):
    return sha(canonical_bytes(objects))


def derive_freeze(search):
    names = {
        "brief": ROOT / "docs/briefs/PHASE-2S-ENGINEER.md",
        "raw_manifest": DOC / "sources.json",
        "audit_calendar": DOC / "windows.json",
        "exposures": DOC / "exposures.json",
        "rights": ROOT / "docs/phase-2r/source-policy.json",
        "features": DOC / "coordinates.json",
        "transport": DOC / "transport.json",
        "test_access": DOC / "access.json",
        "implementation": DOC / "implementation.json",
        "dependency_lock": ROOT / "pyproject.toml",
        "model_inputs": DOC / "models.json",
    }
    return signal_freeze(
        search=search,
        protocol_path=DOC / "protocol.json",
        parents=names,
        metadata=read("implementation.json")["freeze_metadata"],
    )


def check_chronology(report, rows):
    known = {r["date"]: r for r in rows}
    for attempt in report["attempts"]:
        for block, stats in attempt["blocks"].items():
            bounds = attempt["ranges"][block]
            if bounds is None:
                continue
            lo, hi = map(date.fromisoformat, bounds)
            clock = instant(stats["version_cutoff_utc"])
            complete = matched = expected = 0
            for n in range((hi - lo).days + 1):
                day = lo + timedelta(days=n)
                expected += len(slots(day))
                obs = known.get(str(day))
                if obs is None:
                    continue
                if instant(obs["latest_selected_version"]) <= clock:
                    matched += obs["joint_slots"]
                    complete += int(obs["joint_slots"] == len(slots(day)))
                elif instant(obs["earliest_selected_version"]) <= clock:
                    raise ValueError(
                        "block clock splits a daily range; aggregate is insufficient"
                    )
            require(
                (complete, matched, expected)
                == (
                    stats["complete_days"],
                    stats["matched_slots"],
                    stats["expected_slots"],
                ),
                "independent block arithmetic differs",
            )
        require(attempt["reasons"], "unexpected eligible split")


def private_metadata(store, old):
    masks = []
    bounds = []
    lineage = {}
    targets = {}
    for day, rows, _ in probe_days(store, old):
        mask = blind_day(day, rows)
        masks.append(mask)
        vv = mask.known_version_times()
        bounds.append(
            {
                "date": str(day),
                "joint_slots": len(vv),
                "earliest_selected_version": vv[0].isoformat(),
                "latest_selected_version": vv[-1].isoformat(),
            }
        )
        lineage[str(day)] = feature_lineage(rows)
        targets[str(day)] = target_lineage(rows)
    return masks, bounds, lineage, targets


def verify(store=None, old=None):
    for name, want in read("checksums.json").items():
        require(sha((ROOT / name).read_bytes()) == want, "artifact hash " + name)
    coord = read("coordinates.json")
    reviewer = read("independent-review.json")
    transport = read("transport.json")
    ledger = read("sources.json")
    exposed = read("exposures.json")["outcome_exposed_dates"]
    audit = read("windows.json")
    search = audit["search"]
    check_chronology(search, audit["day_version_bounds"])
    require(
        len(exposed) == 6 and len(audit["day_version_bounds"]) == 12,
        "exposure/coverage",
    )
    for tag, class_ in [("old", "known_preexposed_days"), ("pilot", "unopened_pilot")]:
        rows = ledger[tag]
        independent = reviewer[class_]
        require(
            sum(x["body_bytes"] for x in rows) == independent["exact_saved_bytes"],
            "acquired bytes",
        )
        require(
            sum(x["rows"] for x in rows) == independent["provider_rows"], "row totals"
        )
        for r in rows:
            v = independent["parents"][r["request"]["id"]]
            require(
                (v["receipt_sha256"], v["body_sha256"])
                == (r["receipt_sha256"], r["sha256"]),
                "independent immutable IDs",
            )
    independently = (
        reviewer["known_preexposed_days"]["days"] + reviewer["unopened_pilot"]["days"]
    )
    for r, i in zip(coord["days"], independently, strict=True):
        require(
            r["date"] == i["date"]
            and r["complete"]
            and r["offset_0"] == i["offset_counts"]["0"]
            and r["offset_30"] == i["offset_counts"]["30"],
            "offset replay",
        )
        require(
            r["feature_lineage_sha256"] == i["offset_lineage_sha256"],
            "coordinate lineage drift",
        )
    t = transport["gate"]
    elapsed = (
        instant(transport["browser_end_utc"]) - instant(transport["browser_start_utc"])
    ).total_seconds()
    full_ids = {r["id"] for r in plan(True)}
    have_ids = {i["request"]["id"] for i in ledger["old"] + ledger["pilot"]}
    remaining = len(full_ids - have_ids)
    require(
        elapsed == t["elapsed_seconds"] and remaining == t["remaining_ids"],
        "transport inputs",
    )
    projected = forecast_budget(elapsed, len(ledger["pilot"]), remaining)
    require(
        projected == t["estimated_seconds_with_headroom"]
        and projected == reviewer["transport"]["projected_bulk_seconds"]
        and projected > 5400,
        "transport budget",
    )
    require(
        Counter(x["tier"] for x in search["attempts"]) == {"regular": 14, "pilot": 21}
        and search["status"] == "BLOCKED",
        "window search",
    )
    frozen = derive_freeze(search)
    require(
        frozen == read("freeze.json")
        and frozen["state"] == "INCOMPLETE_NO_FIT"
        and frozen["signed_review"] is None,
        "freeze drift",
    )
    try:
        require_signal_permit(frozen, trusted_freeze_sha256=hashes(frozen))
    except ValueError:
        pass
    else:
        raise ValueError("negative freeze improperly permits fit")
    require(
        read("models.json")["real_validation_days"] == 0
        and read("access.json")["test_target_joins"] == 0,
        "scope",
    )
    print(
        "PASS public: 24 receipts, all offset fingerprints, 35 layouts, throughput arithmetic and negative freeze"
    )
    if store is None:
        return
    require(
        audit_requests(old, plan()) == ledger["old"]
        and audit_requests(store, pilot_plan()) == ledger["pilot"],
        "private receipt drift",
    )
    require(
        bulk_gate(store, old) == t and audit_pilot(store, old) == coord,
        "transport or coordinate replay",
    )
    masks, bounds, lf, lt = private_metadata(store, old)
    require(
        bounds == audit["day_version_bounds"]
        and hashes(lf) == audit["private_features_sha256"]
        and hashes(lt) == audit["private_target_lineage_sha256"],
        "private lineage",
    )
    actual = search_signal_windows(
        masks,
        snapshot_utc=instant(search["snapshot_utc"]),
        exposed_days=list(map(date.fromisoformat, exposed)),
    )
    require(actual == search, "private split replay mismatch")
    print(
        "PASS private: 1,211,740 bytes, 576 joint half-hours, 288 observations per offset, stage clocks and exact split replay"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--private",
        action="store_true",
        help="read the local original snapshot objects and receipts",
    )
    parser.add_argument("--store", type=Path, default=STORE)
    parser.add_argument("--old", type=Path, default=OLD)
    args = parser.parse_args()
    verify(args.store if args.private else None, args.old)
