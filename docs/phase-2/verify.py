"""Public, offline receipt replay. Optional private data remain under var/raw."""

import argparse
import hashlib
import json
import tempfile
from datetime import date, datetime, time, timedelta, UTC
from pathlib import Path
from zoneinfo import ZoneInfo

from isobar.assessment import blocked_assessment
from isobar.acquire import encode
from isobar.preflight import probe_report, feature_audit

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/phase-2"


def read(name):
    return json.loads((DOC / name).read_bytes())


def verify(raw=None):
    for name, digest in read("checksums.json")["files"].items():
        actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"changed artifact: {name}")
    source = read("source-ledger.json")
    probes = source["probes"]
    review = read("independent-review.json")
    for group, field in (
        ("displayed_json_recomputed", "sha256_utf8_display"),
        ("safari_downloads_recomputed", "sha256_downloaded_file"),
    ):
        for key, row in review[group].items():
            assert probes[key]["body_sha256"] == row[field], key
    assert probes["fuel_publication"]["body_sha256"] == probes["outturn"]["body_sha256"]
    assert [probes[k]["definitely_late_issues"] for k in ("late", "recent")] == [5, 2]
    assert [probes[k]["unique_utc"] for k in ("spring", "autumn", "windfor_wide")] == [
        46,
        50,
        73,
    ]
    assert sum(r["rows"] for r in probes.values()) == 256
    zone = ZoneInfo("Europe/London")
    counts = read("coverage-audit.json")
    start = date(2024, 1, 1)
    end = date(2026, 11, 24)

    def midnight(d):
        return datetime.combine(d, time.min, zone).astimezone(UTC)

    expected = (midnight(end + timedelta(days=1)) - midnight(start)) // timedelta(
        minutes=30
    )
    assert (counts["days"], counts["expected_slots"]) == (
        (end - start).days + 1,
        expected,
    )
    attempts = counts["search"]["attempts"]
    assert len(attempts) == 14 and all(a["reasons"] for a in attempts)
    assert all(
        a["test_calendar_days"] == n
        for a, n in zip(attempts, [365, 240] * 7, strict=True)
    )
    assert (
        sum(int(v["qualified_slots"]) for v in counts["monthly_denominators"].values())
        == 0
    )
    with tempfile.TemporaryDirectory() as tmp:
        _, freeze = blocked_assessment(DOC, ROOT / "docs/blueprint", tmp)
        for name in ("coverage-audit.json", "protocol-freeze.json"):
            assert (Path(tmp) / name).read_bytes() == (DOC / name).read_bytes(), name
    assert freeze["state"] == "INCOMPLETE_NO_FIT"
    assert freeze["freeze_before_fit"]["reviewer_and_approval_timestamp_utc"] is None
    if raw:
        for func, name in (
            (probe_report, "source-ledger.json"),
            (feature_audit, "feature-audit.json"),
        ):
            assert (
                encode(func(raw, source["snapshot"], read("preflight-requests.json")))
                == (DOC / name).read_bytes()
            )
    print(
        "PASS: artifact hashes, dated source checks, split arithmetic, 14 rejections and byte-identical freeze replay"
    )
    if raw:
        print("PASS: private receipts and feature audit replay byte for byte")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path)
    verify(parser.parse_args().raw)
