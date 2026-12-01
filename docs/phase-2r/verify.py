"""Replay the committed Phase 2R disposition offline. Add --raw to verify the private archive."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path

from isobar.acquire import sha
from isobar.calendar import instant, slots
from isobar.freeze import canonical_bytes
from isobar.recovery_acquire import plan, reopen, stamp
from isobar.recovery_data import preflight_audit, select
from isobar.recovery_freeze import (
    SnapshotDay,
    recovery_freeze,
    require_recovery_permit,
    search_recovery_windows,
)

DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[1]


def read(name):
    return json.loads((DOC / name).read_bytes())


def require(value, message):
    if not value:
        raise ValueError(message)


def derive_search(calendar, exposures):
    return search_recovery_windows(
        [SnapshotDay.from_record(r) for r in calendar["days"]],
        snapshot_utc=instant(calendar["snapshot_utc"]),
        exposed_days=list(map(date.fromisoformat, exposures["outcome_exposed_dates"])),
        coverage_start=date.fromisoformat(calendar["coverage_start"]),
    )


def derive_freeze(search):
    names = {
        "brief": ROOT / "docs/briefs/PHASE-2R-ENGINEER.md",
        "raw_manifest": DOC / "source-ledger.json",
        "audit_calendar": DOC / "coverage-audit.json",
        "exposures": DOC / "exposures.json",
        "rights": DOC / "source-policy.json",
        "features": DOC / "feature-audit.json",
        "test_access": DOC / "access.json",
        "implementation": DOC / "implementation.json",
        "dependency_lock": ROOT / "pyproject.toml",
        "model_inputs": DOC / "model-inputs.json",
    }
    return recovery_freeze(
        search=search,
        protocol_path=DOC / "protocol.json",
        parents=names,
        metadata=read("implementation.json")["freeze_metadata"],
    )


def selected_lineage(raw):
    """Private provenance for selected *native* readings; no inference about hourly support."""
    tables = {}
    for r in plan():
        src = r["source"]
        day = date.fromisoformat(r["first"])
        readings, _ = select(day, src, reopen(raw, r))
        tables[r["id"]] = [
            {
                "key_utc": stamp(x.key),
                "version_utc": stamp(x.version),
                "source_body_sha256": x.body_sha256,
                "zero_based_row_index": x.index,
                "row_sha256": x.row_sha256,
            }
            for _, x in sorted(readings.items())
        ]
    return tables


def lineage_commitment(tables):
    return {
        k: {"selected_native_keys": len(v), "sha256": sha(canonical_bytes(v))}
        for k, v in tables.items()
    }


def verify(raw=None):
    for name, digest in read("checksums.json").items():
        require(sha((ROOT / name).read_bytes()) == digest, f"hash mismatch: {name}")
    ledger = read("source-ledger.json")
    receipts = ledger["receipts"]
    require(
        len(receipts) == 15 and sum(r["rows"] for r in receipts) == 3016,
        "source counts",
    )
    require([r["request"] for r in receipts] == plan(), "preflight request mismatch")
    review = read("independent-review.json")
    registry = read("exposures.json")
    require(
        set(x["date"] for x in ledger["days"])
        <= set(registry["outcome_exposed_dates"]),
        "exposure leak",
    )
    for obs, check in zip(ledger["days"], review["date_probes"], strict=True):
        require(
            obs["date"] == check["day"]
            and obs["expected_half_hours"] == check["expected_half_hours"],
            "date and DST",
        )
        for s, f in (
            ("WINDFOR", "precutoff_hour_keys"),
            ("FUELHH", "wind_target_keys"),
            ("DISEBSP", "price_target_keys"),
        ):
            require(
                obs["native_counts"][s]["selected"] == check[f],
                "independent key-count mismatch",
            )
        require(
            obs["selected_forecast_releases"] == check["selected_publication_utc"],
            "release mismatch",
        )
        require(
            obs["negative_price_slots"] == check["negative_price_slots"],
            "negative price mismatch",
        )
    for r in receipts:
        src, day = r["request"]["source"], r["request"]["first"]
        par = next(c["parents"][src] for c in review["date_probes"] if c["day"] == day)
        require(
            (r["receipt_sha256"], r["sha256"])
            == (par["receipt_sha256"], par["body_sha256"]),
            "independent raw hash mismatch",
        )
    calendar = read("coverage-audit.json")
    search = derive_search(calendar, registry)
    require(search == calendar["search"], "chronological replay mismatch")
    attempts = search["attempts"]
    require(
        Counter(a["tier"] for a in attempts) == {"regular": 14, "pilot": 21},
        "window attempts",
    )
    require(
        all(
            b["matched_slots"] == b["complete_days"] == 0
            for a in attempts
            for b in a["blocks"].values()
        ),
        "nonzero admission",
    )
    freeze = derive_freeze(search)
    require(
        freeze == read("freeze.json") and freeze["state"] == "INCOMPLETE_NO_FIT",
        "freeze replay",
    )
    try:
        require_recovery_permit(
            freeze, trusted_freeze_sha256=sha(canonical_bytes(freeze))
        )
    except ValueError:
        pass
    else:
        raise ValueError("negative freeze admitted")
    require(
        not read("access.json")["test_target_joins"]
        and not read("model-inputs.json")["projection_sha256"],
        "unexpected model inputs",
    )
    print(
        "PASS: public artifact hashes, 15 receipt and body commitments, six exposures, 35 window attempts and negative freeze"
    )
    if raw is None:
        return
    require(preflight_audit(raw) == ledger, "private source replay differs")
    require(
        lineage_commitment(selected_lineage(raw)) == read("native-lineage.json"),
        "complete native lineage mismatch",
    )
    for check in review["date_probes"]:
        day = date.fromisoformat(check["day"])
        trace = check["seeded_row_trace"]
        key = min(
            slots(day)[::2],
            key=lambda k: sha(
                ("isobar-2r/audit/1729/" + str(day) + "|" + stamp(k)).encode()
            ),
        )
        require(stamp(key) == trace["key_utc"], "review seed/key mismatch")
        for request in (s for s in plan() if s["first"] == str(day)):
            src = request["source"]
            pkt = reopen(raw, request)
            reading = select(day, src, pkt)[0][key]
            row = json.loads(pkt[1])["data"][reading.index]
            require(
                sha(canonical_bytes(row))
                == trace["3_source_row_fingerprints_sha256"][src],
                "review trace mismatch",
            )
    print(
        "PASS: 544,220 provider bytes, source clocks, candidate versions and 15 independent row fingerprints replayed offline"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, help="private v1.1 snapshot directory")
    verify(p.parse_args().raw)
