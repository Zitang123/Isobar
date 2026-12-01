"""Auditor-side study 1.1. Provider-native records, immutable version selection and preflight."""

from __future__ import annotations

import json
import math
from pathlib import Path
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime

from .acquire import encode, sha
from .calendar import STEP, cutoff, instant, slots
from .recovery_acquire import PREFLIGHT, SOURCES, plan, receipt_path, reopen, stamp
from .recovery_freeze import SnapshotDay

# The current WINDFOR data catalogue and native schema establish timestamps only.
# A successor with different provider documentation must version its evidence and rules.
INTERVAL_VERDICT = "UNVERIFIED_TWO_SETTLEMENT_PERIODS"


@dataclass(frozen=True)
class Reading:
    key: datetime
    version: datetime
    value: float
    body_sha256: str
    index: int
    row_sha256: str


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("missing or nonfinite quantity")
    return value


def energy(mw):
    if number(mw) < 0:
        raise ValueError("negative wind")
    return mw / 400.0


def paired_slots(day, hour, valid_until):
    """Map a positively specified one-hour interval to two real UTC settlement starts."""
    if hour not in slots(day)[::2] or valid_until != hour + 2 * STEP:
        raise ValueError("unproved or misaligned complete UTC hour")
    return hour, hour + STEP


def select(day, source, packet):
    """Select latest admissible version of each native key. Quarantine ambiguous winning records."""
    receipt, payload = packet
    if source not in SOURCES or source != receipt["request"]["source"]:
        raise ValueError("source mismatch")
    body = json.loads(payload)
    rows = body["data"]
    if (
        source == "DISEBSP" and body.get("metadata", {}).get("datasets") != [source]
    ) or len(rows) != receipt["rows"]:
        raise ValueError("response identity/count mismatch")
    keys = slots(day)
    expected = set(keys[::2] if source == "WINDFOR" else keys)
    versions = defaultdict(list)
    issues = Counter()
    bad_keys = set()
    retrieved = instant(receipt["retrieved_utc"])
    forecast = source == "WINDFOR"
    for i, row in enumerate(rows):
        if source != "DISEBSP" and row.get("dataset") != source:
            raise ValueError("foreign dataset")
        key = instant(row["startTime"])
        if key not in expected:
            if keys[0] <= key < keys[-1] + STEP:
                raise ValueError("off-grid source timestamp")
            continue  # A published forecast or weekly source batch includes other delivery dates.
        if not forecast:
            if (
                row.get("settlementDate") != str(day)
                or type(row.get("settlementPeriod")) is not int
                or row["settlementPeriod"] != keys.index(key) + 1
            ):
                raise ValueError("settlement alias disagrees with UTC")
            if source == "FUELHH" and row.get("fuelType") != "WIND":
                raise ValueError("wrong fuel")
        field = "createdDateTime" if source == "DISEBSP" else "publishTime"
        try:
            v = instant(row[field])
        except (ValueError, KeyError, TypeError):
            bad_keys.add(key)
            issues["unknown_version"] += 1
            continue
        if v > retrieved or (not forecast and v < key + STEP):
            bad_keys.add(key)
            issues["inconsistent_source_clock"] += 1
            continue
        if forecast and v > cutoff(day):
            issues["after_decision"] += 1
            continue
        versions[key].append((v, i, row))
    selected = {}
    for key, group in versions.items():
        if key in bad_keys:
            continue
        latest = max(v for v, _, _ in group)
        winners = [(i, row) for v, i, row in group if v == latest]
        i, row = winners[0]
        if any(other != row for _, other in winners):
            issues["conflicting_latest_version"] += 1
            continue
        try:
            if source == "DISEBSP":
                x = number(row.get("systemSellPrice"))
                if number(row.get("systemBuyPrice")) != x:
                    raise ValueError("unequal single prices")
            else:
                x = number(row.get("generation"))
                if x < 0:
                    raise ValueError("negative wind")
            # Hash only valid, finite rows. The exact row is addressed by body hash and array index.
            selected[key] = Reading(
                key, latest, x, receipt["sha256"], i, sha(encode(row))
            )
        except ValueError:
            issues["invalid_latest_value"] += 1
    issues["missing_native_keys"] = len(expected - selected.keys())
    return selected, dict(issues)


def projected_day(day, native, hour_ends, split=None):
    """Auditor transform for explicitly qualified validity intervals. Omit all values in blind masks."""
    admitted = {}
    for t, forecast in native["WINDFOR"].items():
        if t not in hour_ends:
            continue
        for k in paired_slots(day, t, hour_ends[t]):
            if k in native["FUELHH"] and k in native["DISEBSP"]:
                admitted[k] = forecast
    keys = tuple(sorted(admitted))
    wind = native["FUELHH"]
    price = native["DISEBSP"]
    if split is None:
        return SnapshotDay(
            day,
            keys,
            tuple(wind[k].version for k in keys),
            tuple(price[k].version for k in keys),
        )
    if split not in ("fit", "calibration", "validation") or keys != slots(day):
        raise ValueError("forbidden split or incomplete model day")
    return {
        "date": str(day),
        "split": split,
        "delivery_utc": list(map(stamp, keys)),
        "hourly_start_utc": list(map(stamp, keys[::2])),
        "hourly_forecast_mw": [admitted[k].value for k in keys[::2]],
        "hourly_publish_utc": [stamp(admitted[k].version) for k in keys[::2]],
        "targets": [[energy(wind[k].value), price[k].value] for k in keys],
        "target_version_utc": [
            [stamp(wind[k].version), stamp(price[k].version)] for k in keys
        ],
    }


def supported_hours(day, forecasts, rules):
    """Resolve only reviewed WINDFOR validity contracts covering this delivery date."""
    applicable = [
        rule
        for rule in rules
        if date.fromisoformat(rule["first"]) <= day <= date.fromisoformat(rule["last"])
    ]
    if not applicable:
        return {}
    if len(applicable) != 1:
        raise ValueError("overlapping interval interpretations")
    rule = applicable[0]
    if (
        rule["dataset"] != "WINDFOR"
        or rule["meaning"] != "applies_from_start_through_two_settlement_periods"
        or not rule.get("provider_document_url")
        or not rule.get("provider_document_section")
    ):
        raise ValueError("incomplete interval evidence")
    return {key: key + 2 * STEP for key in forecasts}


def preflight_audit(root, policy_path=None):
    # A market-data refresh cannot alter the study's interpretation. New authoritative
    # documentation can be admitted in a separately reviewed source-policy revision.
    if policy_path is None:
        policy_path = (
            Path(__file__).resolve().parents[2] / "docs/phase-2r/source-policy.json"
        )
    document = Path(policy_path).read_bytes()
    if (
        sha(document)
        != "045f09f1bd7f7c45463ce213d387f7b7591d6f2fb7c2e4fb756dd6c3fbb82b45"
    ):
        raise ValueError("unreviewed source-policy revision")
    policy = json.loads(document)
    rules = policy["reviewed_hourly_support"]
    requests = plan()
    days = []
    receipts = []
    failures = []
    if policy["rights"]["status"] != "PASS_PRIVATE_RESEARCH_AND_ATTRIBUTED_AGGREGATES":
        failures.append("SOURCE_RIGHTS_UNQUALIFIED")
    for d in map(date.fromisoformat, PREFLIGHT):
        keys = slots(d)
        native = {}
        counts = {}
        for r in (r for r in requests if r["first"] == str(d)):
            source = r["source"]
            try:
                receipt, body = reopen(root, r)
                native[source], issues = select(d, source, (receipt, body))
                counts[source] = {"selected": len(native[source]), "issues": issues}
                receipts.append(
                    dict(
                        receipt, receipt_sha256=sha(receipt_path(root, r).read_bytes())
                    )
                )
                if issues["missing_native_keys"]:
                    failures.append(f"{d}/{source}: incomplete")
            except (OSError, TypeError, ValueError, KeyError) as exc:
                failures.append(f"{d}/{source}: {exc}")
                native[source] = {}
        ends = supported_hours(d, native["WINDFOR"], rules)
        if not set(keys[::2]).issubset(ends) and INTERVAL_VERDICT not in failures:
            failures.append(INTERVAL_VERDICT)
        mask = projected_day(d, native, ends)
        days.append(
            {
                "date": str(d),
                "cutoff_utc": stamp(cutoff(d)),
                "expected_hours": len(keys) // 2,
                "expected_half_hours": len(keys),
                "native_counts": counts,
                "selected_forecast_releases": sorted(
                    {stamp(x.version) for x in native["WINDFOR"].values()}
                ),
                "wind_version_lag_seconds_range": lag_range(native["FUELHH"]),
                "price_creation_lag_seconds_range": lag_range(native["DISEBSP"]),
                "negative_price_slots": sum(
                    x.value < 0 for x in native["DISEBSP"].values()
                ),
                "generation_over_50_mwh_slots": sum(
                    energy(x.value) > 50 for x in native["FUELHH"].values()
                ),
                "approved_half_hour_slots": len(mask.eligible_utc),
            }
        )
    return {
        "schema": "isobar.preflight/1.1",
        "status": "FAIL" if failures else "PASS",
        "failures": failures,
        "evidence_class": "observed_exposed_provider_samples",
        "days": days,
        "receipts": receipts,
    }


def lag_range(values):
    seconds = [(x.version - x.key - STEP).total_seconds() for x in values.values()]
    return [min(seconds), max(seconds)] if seconds else None
