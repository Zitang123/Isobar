"""Produce value-free transport evidence from the immutable archive and host clocks."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from isobar.calendar import instant
from isobar.recovery_acquire import plan, receipt_path, reopen
from isobar.signal_acquire import audit_requests, pilot_plan


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def report(root, old, pilot_observation, gate_path, bulk_job):
    gate = read(gate_path)
    job = read(bulk_job)
    requests = plan(True)
    pilot = pilot_plan()
    records = []
    counts = Counter()
    by_status = Counter()
    timing = read(root / "measurements/http-end.json")
    probes = audit_requests(root, pilot)
    if probes != timing["receipts"] or job["exit_code"] != 0:
        raise ValueError("Pilot replay or bulk process completion failed")
    if gate["status"] != "PASS" or not gate["pilot_coordinate_check"]:
        raise ValueError("Missing original transport authorisation")
    for req in requests:
        rec, body = reopen(root, req)
        fresh = rec["capture"] == "http_body"
        attempts = list((root / "attempts" / req["id"]).glob("[0-9]"))
        if not fresh and receipt_path(old, req).read_bytes() != receipt_path(root, req).read_bytes():
            raise ValueError("Legacy receipt differs from its original")
        if fresh and (not attempts or rec["http_status"] != 200):
            raise ValueError("Missing HTTP attempt or successful response")
        counts["fresh_http" if fresh else "reused"] += 1
        counts["attempts"] += len(attempts)
        counts["retries"] += max(0, len(attempts) - 1)
        counts["body_bytes"] += len(body)
        by_status[str(rec["http_status"])] += 1
        records.append([req["id"],digest(receipt_path(root, req).read_bytes()),rec["sha256"]])
    manifest = json.dumps(records, separators=(",", ":"), ensure_ascii=True).encode()
    session = read(root / "sessions/bulk.json")
    elapsed = (instant(job["end_utc"]) - instant(session["opened_utc"])).total_seconds()
    if not 0 < elapsed <= session["limit_seconds"] or gate["remaining_ids"] != len(requests) - len(pilot) - counts["reused"]:
        raise ValueError("Acquisition budget or original request count mismatch")
    return {
        "schema": "isobar.january-transport/1", "host_region": "lhr1",
        "pinned_main": "b7efa7d8564e6357d87e66dcaa0b180a6b453588",
        "pilot_observation": read(pilot_observation), "pilot_receipts": probes,
        "gate_before_bulk": gate, "bulk_job": job, "bulk_session": session,
        "archive_throughput_seconds": elapsed, "planned_requests": len(requests),
        "archive_request_and_receipt_hash_list_sha256": digest(manifest),
        "archive_hash_serialization": "UTF-8 compact JSON of ordered [request ID,receipt SHA-256,body SHA-256] arrays in plan(True) order; no newline",
        "archive_counts_including_pilot": dict(counts), "archive_http_statuses": dict(by_status),
        "provider": "Contains BMRS data © Elexon Limited copyright and database right 2026."
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("store", "old", "pilot-observation", "gate", "bulk-job", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    a = cli.parse_args()
    blob = report(a.store, a.old, a.pilot_observation, a.gate, a.bulk_job)
    with a.out.open("x") as f:
        f.write(json.dumps(blob, indent=2, sort_keys=True) + "\n")
