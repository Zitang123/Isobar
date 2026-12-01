"""Private provider snapshots for retrospective v1.1. Run with python -m isobar.recovery_acquire."""

from __future__ import annotations
import argparse
import json
import plistlib
import subprocess
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from .acquire import NoRedirect, once, sha, encode
from .calendar import cutoff, instant

API = "https://data.elexon.co.uk/bmrs/api/v1/"
FIRST = date(2024, 1, 1)
LAST = date(2026, 11, 29)
PREFLIGHT = ("2024-01-01", "2024-03-31", "2024-10-27", "2025-01-15", "2026-11-24")
SOURCES = ("WINDFOR", "FUELHH", "DISEBSP")
DAY = timedelta(days=1)
MAX_BODY = 16 * 1024 * 1024
SNAPSHOT = "study-20261201"
STORE = Path("var/raw") / "v1_1" / SNAPSHOT


def stamp(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def req(source, left, right):
    if source not in SOURCES or right < left or (right - left).days > 6:
        raise ValueError("invalid dated resource or batch")
    if source == "WINDFOR":
        # For even the first delivery day search back to the morning before the
        # last decision day. Once a key is found, all newer eligible publications
        # are inside this request up to its origin. No nearest-hour matching.
        lo = cutoff(left) - DAY
        hi = cutoff(right)
        url = "datasets/WINDFOR?" + urlencode(
            {"publishDateTimeFrom": stamp(lo), "publishDateTimeTo": stamp(hi)}
        )
    elif source == "FUELHH":
        url = "datasets/FUELHH?" + urlencode(
            {
                "settlementDateFrom": str(left),
                "settlementDateTo": str(right),
                "fuelType": "WIND",
            }
        )
    else:
        if left != right:
            raise ValueError("DISEBSP requires one settlement date")
        url = "balancing/settlement/system-prices/" + str(left)
    return {
        "id": f"{source}_{left}_{right}",
        "source": source,
        "first": str(left),
        "last": str(right),
        "url": API + url,
    }


def plan(bulk=False):
    if not bulk:
        return [
            req(s, d, d) for d in map(date.fromisoformat, PREFLIGHT) for s in SOURCES
        ]
    # This experiment's immutable calendar cap, measured against the declared 1 Dec snapshot.
    last = min(LAST, date(2026, 11, 24))
    out = []
    for src in SOURCES:
        d = FIRST
        while d <= last:
            end = min(last, d + (6 * DAY if src != "DISEBSP" else 0 * DAY))
            out.append(req(src, d, end))
            d = end + DAY
    return out


def receipt_path(root, r):
    return root / "receipts" / (r["id"] + ".json")


def reopen(root, r):
    meta = json.loads(receipt_path(root, r).read_bytes())
    if meta["request"] != r:
        raise ValueError("request mismatch")
    digest = meta["sha256"]
    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        raise ValueError("invalid raw object id")
    data = (root / "objects" / digest).read_bytes()
    if sha(data) != digest or len(data) != meta["body_bytes"]:
        raise ValueError("immutable body mismatch")
    return meta, data


def save(root, r, data, when, method, headers=None, status=None):
    if not data or len(data) > MAX_BODY:
        raise ValueError("body size")
    obj = json.loads(data)
    if (
        not isinstance(obj, dict)
        or not isinstance(obj.get("data"), list)
        or obj.get("next")
        or obj.get("nextPage")
    ):
        raise ValueError("incomplete/non-dataset response")
    if not isinstance(when, datetime) or when.utcoffset() is None:
        raise ValueError("retrieval timezone")
    digest = sha(data)
    m = {
        "request": r,
        "sha256": digest,
        "body_bytes": len(data),
        "rows": len(obj["data"]),
        "retrieved_utc": when.isoformat(),
        "capture": method,
        "headers": headers,
        "http_status": status,
        "parser": "elexon-snapshot/1.1",
        "attribution": "Contains BMRS data © Elexon Limited copyright and database right 2026.",
    }
    once(root / "objects" / digest, data)
    once(receipt_path(root, r), encode(m))
    return m


def download(root, requests, limit, phase="preflight"):
    """One serial GET at a time, fixed request list, capped retries and monotonic deadline."""
    if (
        phase not in ("preflight", "bulk")
        or limit > {"preflight": 1800, "bulk": 5400}[phase]
    ):
        raise ValueError("invalid acquisition budget")
    session = root / "sessions" / (phase + ".json")
    if not session.exists():
        once(
            session,
            encode(
                {"opened_utc": datetime.now(UTC).isoformat(), "limit_seconds": limit}
            ),
        )
    clock = json.loads(session.read_bytes())
    remaining = (
        instant(clock["opened_utc"])
        + timedelta(seconds=min(clock["limit_seconds"], limit))
        - datetime.now(UTC)
    ).total_seconds()
    end = time.monotonic() + max(0, remaining)
    op = build_opener(NoRedirect)
    start = time.monotonic()
    for r in requests:
        if r != req(
            r["source"], date.fromisoformat(r["first"]), date.fromisoformat(r["last"])
        ):
            raise ValueError("unrecognised acquisition request")
        if receipt_path(root, r).exists():
            reopen(root, r)
            continue
        for attempt in range(1, 4):
            prefix = root / "attempts" / r["id"] / str(attempt)
            if prefix.exists():
                continue
            if time.monotonic() >= end:
                raise TimeoutError("acquisition deadline")
            once(prefix, encode({"start": datetime.now(UTC).isoformat()}))
            try:
                request = Request(
                    r["url"],
                    headers={
                        "Accept": "application/json",
                        "Accept-Encoding": "identity",
                    },
                )
                with op.open(
                    request, timeout=min(20, max(1, end - time.monotonic()))
                ) as resp:
                    status = resp.status
                    headers = {
                        k: resp.headers[k]
                        for k in ("Content-Type", "ETag", "Date", "Last-Modified")
                        if resp.headers[k]
                    }
                    if status != 200:
                        raise ValueError("non-successful response")
                    save(
                        root,
                        r,
                        resp.read(MAX_BODY + 1),
                        datetime.now(UTC),
                        "http_body",
                        headers,
                        status,
                    )
                time.sleep(0.25)
                break
            except (OSError, ValueError) as exc:
                once(prefix.with_suffix(".error"), encode({"error": str(exc)}))
                if isinstance(exc, HTTPError) and exc.code not in (
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    raise
                if isinstance(exc, URLError) and "nodename" in str(exc):
                    raise
                if attempt == 3:
                    raise
                time.sleep(min(2**attempt, max(0, end - time.monotonic())))
        else:
            raise ValueError("request attempts exhausted: " + r["id"])
    return round(time.monotonic() - start, 3)


def ingest_browser(root, requests, directory):
    """macOS browser downloads only. Match OS-stamped source URL and completion date."""
    by_url = {v["url"]: v for v in requests if not receipt_path(root, v).exists()}
    now = datetime.now(UTC)
    for f in directory.glob("*.json"):
        if not by_url:
            break
        if (now.timestamp() - f.stat().st_mtime) > 7200:
            continue

        def attr(k):
            x = subprocess.run(
                ["xattr", "-px", "com.apple.metadata:" + k, str(f)], capture_output=True
            )
            return (
                plistlib.loads(bytes.fromhex(x.stdout.decode()))
                if x.returncode == 0
                else []
            )

        origin = attr("kMDItemWhereFroms")
        if not origin or origin[0] not in by_url:
            continue
        times = attr("kMDItemDownloadedDate")
        when = times[0].replace(tzinfo=UTC) if times else now
        try:
            save(
                root,
                by_url[origin[0]],
                f.read_bytes(),
                when,
                "browser_download"
                if times
                else "browser_download_first_local_observation",
            )
        except (ValueError, OSError):
            continue
        del by_url[origin[0]]
    return len(by_url)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("plan", "preflight", "bulk", "import-browser"))
    p.add_argument("--store", type=Path, default=STORE)
    args = p.parse_args()
    bulk = args.action == "bulk"
    requests = plan(bulk)
    if args.action == "plan":
        print(json.dumps(plan(), indent=2))
        return
    if args.action == "import-browser":
        print(
            "pending", ingest_browser(args.store, requests, Path.home() / "Downloads")
        )
        return
    if bulk:
        # Stored bytes and the documented source semantics must pass afresh before any bulk request.
        from .recovery_data import preflight_audit

        audit = preflight_audit(args.store)
        if audit["status"] != "PASS":
            raise SystemExit("BLOCKED: " + str(audit["failures"]))
    print(
        "completed in seconds",
        download(
            args.store,
            requests,
            5400 if bulk else 1800,
            "bulk" if bulk else "preflight",
        ),
    )


if __name__ == "__main__":
    main()
