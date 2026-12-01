"""Bounded provider GETs and immutable, restartable private snapshots."""

import hashlib
import json
import os
import re
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .calendar import instant

LIMIT = 1 << 20
HEADERS = (
    "Date",
    "Content-Type",
    "Content-Length",
    "Content-Encoding",
    "Last-Modified",
    "ETag",
)
SAFE_ID = re.compile(r"[a-zA-Z0-9_-]{1,80}\Z")


def sha(body):
    return hashlib.sha256(body).hexdigest()


def encode(data):
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def once(path, body):
    """Atomic create, including concurrent identical writers and interrupted writes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
            try:
                os.link(tmp, path)
            except FileExistsError:
                if path.read_bytes() != body:
                    raise ValueError("immutable snapshot conflict: " + path.name)
        finally:
            tmp.unlink(missing_ok=True)


def validate_request(spec, exposed):
    u = urlsplit(spec["url"])
    q = parse_qs(u.query)
    if u.scheme != "https" or u.username or u.password or u.port or u.fragment:
        raise ValueError("unexpected URL")
    typ = spec["dataset"]
    if (
        typ == "forecast"
        and u.hostname == "api.neso.energy"
        and u.path == "/api/3/action/datastore_search"
    ):
        if (
            q.get("resource_id") != ["7524ec65-f782-4258-aaf8-5b926c17b966"]
            or not 1 <= int(q["limit"][0]) <= 50
        ):
            raise ValueError("unbounded NESO probe")
        return
    prefix = "/bmrs/api/v1/"
    if u.hostname != "data.elexon.co.uk" or not u.path.startswith(prefix):
        raise ValueError("unexpected source")
    route = u.path[len(prefix) :]
    day = spec["date"]
    if typ == "windfor" and route == "datasets/WINDFOR":
        left, right = (
            instant(q[key][0]) for key in ("publishDateTimeFrom", "publishDateTimeTo")
        )
        if 0 < (right - left).total_seconds() <= 4 * 3600:
            return
    if day not in exposed:
        raise ValueError("target date not pre-exposed")
    if typ == "wind" and route == "datasets/FUELHH":
        if spec.get("expected_start") == day + "T00:00:00Z" and q == {
            "publishDateTimeFrom": [day + "T00:30:00Z"],
            "publishDateTimeTo": [day + "T00:30:01Z"],
            "fuelType": ["WIND"],
        }:
            return
        if q == {
            "settlementDateFrom": [day],
            "settlementDateTo": [day],
            "settlementPeriod": ["1"],
            "fuelType": ["WIND"],
        }:
            return
    if (typ, route) in (
        ("price", f"balancing/settlement/system-prices/{day}/1"),
        ("price-summary", f"balancing/settlement/summary/{day}/1"),
    ) and not q:
        return
    raise ValueError("unrecognised or unbounded preflight request")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("redirect needs explicit source review")


def http_get(url):
    req = Request(
        url, headers={"Accept": "application/json", "Accept-Encoding": "identity"}
    )
    with build_opener(NoRedirect).open(req, timeout=15) as response:
        return (
            response.status,
            {k: response.headers[k] for k in HEADERS if response.headers[k]},
            response.read(LIMIT + 1),
        )


def paths(root, snapshot, key):
    if not all(SAFE_ID.fullmatch(s) for s in (snapshot, key)):
        raise ValueError("invalid snapshot/key")
    return Path(root) / "manifests" / snapshot / (key + ".json")


def reopen(root, snapshot, key, spec):
    entry = json.loads(paths(root, snapshot, key).read_bytes())
    if entry["request"] != spec or entry["id"] != key or entry["snapshot"] != snapshot:
        raise ValueError("snapshot request mismatch")
    digest = entry["body_sha256"]
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("invalid object id")
    body = (Path(root) / "objects" / digest).read_bytes()
    if sha(body) != digest or len(body) != entry["bytes"]:
        raise ValueError("raw object hash mismatch")
    return entry, body


def capture(
    root, snapshot, key, spec, body, *, retrieved, kind, status=None, headers=None
):
    if kind not in ("received_http_body", "browser_download", "displayed_json"):
        raise ValueError("unrecognised capture class")
    instant(retrieved)
    if len(body) > LIMIT:
        raise ValueError("body limit")
    if status is not None and status != 200:
        raise ValueError("non-successful response")
    parsed = json.loads(body)
    if not isinstance(parsed, (list, dict)):
        raise ValueError("unexpected provider response")
    if spec["dataset"] in ("wind", "price", "price-summary"):
        records = parsed.get("data", parsed) if isinstance(parsed, dict) else parsed
        records = [records] if isinstance(records, dict) else records
        if any(
            r.get("settlementDate") != spec["date"] or r.get("settlementPeriod") != 1
            for r in records
        ):
            raise ValueError(
                "unexpected target key outside declared preflight exposure"
            )
    digest = sha(body)
    entry = {
        "schema": 1,
        "id": key,
        "snapshot": snapshot,
        "request": spec,
        "retrieved_utc": retrieved,
        "capture_class": kind,
        "status": status,
        "headers": headers,
        "body_sha256": digest,
        "bytes": len(body),
        "attribution": "Supported by National Energy SO Open Data"
        if spec["source"] == "NESO"
        else "Contains BMRS data © Elexon Limited copyright and database right 2026.",
    }
    once(Path(root) / "objects" / digest, body)
    once(paths(root, snapshot, key), encode(entry))
    return entry


def acquire(root, snapshot, plan, keys, *, fetch=http_get):
    """Private bounded diagnostic. Each receipt is independently resumable."""
    keys = list(dict.fromkeys(keys))
    if len(keys) > 12 or len(plan["requests"]) > 12:
        raise ValueError("preflight request cap")
    failures = {}
    ok = {}
    deadline = time.monotonic() + 1200
    for key in keys:
        spec = plan["requests"][key]
        validate_request(spec, plan["exposed_dates"])
        if paths(root, snapshot, key).exists():
            ok[key] = reopen(root, snapshot, key, spec)[0]
            continue
        if time.monotonic() >= deadline:
            failures[key] = "preflight time cap"
            break
        # One attempt per invocation. Persist failures so replay cannot exceed three attempts.
        errors = paths(root, snapshot, key).parent / "attempts" / key
        for attempt in range(1, 4):
            marker = errors / (str(attempt) + ".json")
            if marker.exists():
                continue
            try:
                once(
                    marker,
                    encode(
                        {"attempt": attempt, "began_utc": datetime.now(UTC).isoformat()}
                    ),
                )
                code, headers, body = fetch(spec["url"])
                ok[key] = capture(
                    root,
                    snapshot,
                    key,
                    spec,
                    body,
                    retrieved=datetime.now(UTC).isoformat(),
                    kind="received_http_body",
                    status=code,
                    headers=headers,
                )
            except (URLError, HTTPError, TimeoutError, OSError, ValueError) as exc:
                failures[key] = str(exc)
                once(
                    errors / (str(attempt) + "-failure.json"),
                    encode({"error": str(exc)}),
                )
            break
        else:
            failures[key] = "three attempts exhausted"
        if key in failures:
            break
    return {"completed": list(ok), "failures": failures}
