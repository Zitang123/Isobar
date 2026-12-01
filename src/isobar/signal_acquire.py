"""Bounded 1.2 transport qualification. Run the pilot before authorising an archive."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from .acquire import encode, once, sha
from .calendar import instant
from .recovery_acquire import (
    STORE as OLD,
    SOURCES,
    download,
    ingest_browser,
    plan,
    receipt_path,
    reopen,
    req,
)

STORE = Path("var/raw/v1_2/study-20261201")
WEEK = date(2024, 1, 8)
SEVEN = [WEEK + timedelta(days=i) for i in range(7)]


def pilot_plan():
    return [req(s, WEEK, SEVEN[-1]) for s in SOURCES[:2]] + [
        req("DISEBSP", d, d) for d in SEVEN
    ]


def audit_requests(root, requests):
    """Verify saved bodies by exact content address without printing data."""
    out = []
    for r in requests:
        rec, body = reopen(root, r)
        out.append(
            {
                "request": r,
                "sha256": sha(body),
                "receipt_sha256": sha(receipt_path(root, r).read_bytes()),
                "capture": rec["capture"],
                "retrieved_utc": rec["retrieved_utc"],
                "body_bytes": len(body),
                "rows": rec["rows"],
            }
        )
    return out


def start_clock(root, route):
    path = root / "measurements" / f"{route}-start.json"
    if not path.exists():
        once(
            path,
            encode(
                {
                    "utc": datetime.now(UTC).isoformat(),
                    "request_ids": [r["id"] for r in pilot_plan()],
                }
            ),
        )
    return instant(json.loads(path.read_bytes())["utc"])


def validate_capture(route, start, end, receipts):
    classes = {
        "http": {"http_body"},
        "browser": {"browser_download", "browser_download_first_local_observation"},
    }
    if route not in classes or not 0 < (end - start).total_seconds() <= 1800:
        raise ValueError("invalid pilot route or clock")
    if [r["request"] for r in receipts] != pilot_plan():
        raise ValueError("pilot request set changed")
    for receipt in receipts:
        if (
            receipt["capture"] not in classes[route]
            or not start <= instant(receipt["retrieved_utc"]) <= end
        ):
            raise ValueError("warm cache or capture from a different route")


def pilot(root, route):
    start = start_clock(root, route)
    try:
        if route == "http":
            download(root, pilot_plan(), 1800)
        else:
            if (datetime.now(UTC) - start).total_seconds() > 1800:
                raise TimeoutError("preflight clock")
            if ingest_browser(root, pilot_plan(), Path.home() / "Downloads"):
                return False
        rows = audit_requests(root, pilot_plan())
        end = datetime.now(UTC)
        validate_capture(route, start, end, rows)
        once(
            root / "measurements" / f"{route}-end.json",
            encode(
                {
                    "utc": end.isoformat(),
                    "elapsed_seconds": (end - start).total_seconds(),
                    "receipts": rows,
                }
            ),
        )
        return True
    except (OSError, ValueError) as exc:
        dst = root / "measurements" / f"{route}-error.json"
        if not dst.exists():
            once(dst, encode({"utc": datetime.now(UTC).isoformat(), "error": str(exc)}))
        raise


def reuse(old, root, requests):
    """Pin exact existing request IDs without inventing another retrieval timestamp."""
    for req_ in requests:
        if receipt_path(root, req_).exists():
            reopen(root, req_)
        elif receipt_path(old, req_).exists():
            rec, body = reopen(old, req_)
            once(root / "objects" / rec["sha256"], body)
            once(receipt_path(root, req_), receipt_path(old, req_).read_bytes())


def forecast_budget(seconds, requests, missing):
    if not seconds > 0 or requests < 1 or missing < 0:
        raise ValueError("invalid timing")
    return 1.25 * seconds / requests * missing


def bulk_gate(root, old):
    from .signal_data import audit_pilot

    missing = len(
        [
            r
            for r in plan(True)
            if not any(receipt_path(p, r).exists() for p in (root, old))
        ]
    )
    for route in ("http", "browser"):
        path = root / "measurements" / f"{route}-end.json"
        if not path.is_file():
            continue
        rec = json.loads(path.read_bytes())
        rows = audit_requests(root, pilot_plan())
        if rows != rec["receipts"]:
            raise ValueError("pilot measurement does not match current bytes")
        start = instant(
            json.loads((root / "measurements" / f"{route}-start.json").read_bytes())[
                "utc"
            ]
        )
        validate_capture(route, start, instant(rec["utc"]), rows)
        evidence = audit_pilot(root, old)
        elapsed = (instant(rec["utc"]) - start).total_seconds()
        if elapsed <= 0 or abs(elapsed - rec["elapsed_seconds"]) > 0.001:
            raise ValueError("invalid pilot clock")
        eta = forecast_budget(elapsed, len(rows), missing)
        return {
            "status": "PASS" if eta <= 5400 and evidence["complete"] else "BLOCKED",
            "route": route,
            "elapsed_seconds": elapsed,
            "unique_new_requests": len(rows),
            "remaining_ids": missing,
            "estimated_seconds_with_headroom": eta,
            "pilot_coordinate_check": evidence["complete"],
            "serial_download_route_measured": route == "http",
        }
    return {"status": "BLOCKED", "reason": "no completed measured pilot channel"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action",
        choices=["plan", "pilot", "browser-start", "browser-import", "gate", "bulk"],
    )
    p.add_argument("--store", type=Path, default=STORE)
    p.add_argument("--old", type=Path, default=OLD)
    args = p.parse_args()
    if args.action == "plan":
        print(json.dumps(pilot_plan(), indent=2))
        return
    if args.action == "browser-start":
        print(start_clock(args.store, "browser").isoformat())
        return
    if args.action in ("pilot", "browser-import"):
        route = "http" if args.action == "pilot" else "browser"
        path = args.store / "measurements" / f"{route}-end.json"
        if path.exists():
            recorded = json.loads(path.read_bytes())
            if recorded["receipts"] != audit_requests(args.store, pilot_plan()):
                raise ValueError("pilot receipt drift")
            print("already captured")
            return
        print("complete" if pilot(args.store, route) else "pending")
        return
    gate = bulk_gate(args.store, args.old)
    print(json.dumps(gate, sort_keys=True))
    if args.action == "bulk":
        if gate["status"] != "PASS":
            raise SystemExit("BLOCKED before bulk transport")
        if gate["route"] != "http":
            raise SystemExit(
                "Serial HTTP requires its own measured pilot; browser evidence applies only to the browser route"
            )
        reuse(args.old, args.store, plan(True))
        download(args.store, plan(True), 5400, "bulk")


if __name__ == "__main__":
    main()
