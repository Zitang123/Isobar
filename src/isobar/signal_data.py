"""Private v1.2 auditor. UTC point-predictor mapping, model projections and blind flags."""

from __future__ import annotations

from datetime import date

from .calendar import UTC, cutoff, slots
from .freeze import canonical_bytes, sha256
from .recovery_acquire import PREFLIGHT, SOURCES, plan, reopen, stamp
from .recovery_data import energy, select
from .recovery_freeze import SnapshotDay
from .signal_acquire import SEVEN, pilot_plan


def coordinate(t):
    if t.utcoffset() is None:
        raise ValueError("UTC offset is required")
    t = t.astimezone(UTC)
    if t.minute not in (0, 30) or t.second or t.microsecond:
        raise ValueError("off-grid settlement start")
    return t.replace(minute=0), t.minute


def map_day(day, native):
    """Require an exact native key and decision-time version. Never synthesize a duration."""
    matched = []
    for t in slots(day):
        key, offset = coordinate(t)
        signal = native["WINDFOR"].get(key)
        wind = native["FUELHH"].get(t)
        price = native["DISEBSP"].get(t)
        if None in (signal, wind, price):
            continue
        if (
            signal.key != key
            or signal.version > cutoff(day)
            or wind.key != t
            or price.key != t
        ):
            raise ValueError("native reading disagrees with key or cutoff")
        matched.append((t, offset, signal, wind, price))
    return matched


def blind_day(day, matched):
    return SnapshotDay(
        day,
        tuple(x[0] for x in matched),
        tuple(x[3].version for x in matched),
        tuple(x[4].version for x in matched),
    )


def feature_lineage(matched):
    return [
        [
            stamp(t),
            stamp(sig.key),
            offset,
            stamp(sig.version),
            sig.row_sha256,
            sig.body_sha256,
            sig.index,
        ]
        for t, offset, sig, wind, price in matched
    ]


def target_lineage(matched):
    return [
        [
            stamp(t),
            [
                [stamp(x.version), x.row_sha256, x.body_sha256, x.index]
                for x in (wind, price)
            ],
        ]
        for t, offset, sig, wind, price in matched
    ]


def project(day, matched, split):
    """Only a complete non-test split can enter the modelling projection."""
    if split not in ("fit", "calibration", "validation") or tuple(
        x[0] for x in matched
    ) != slots(day):
        raise ValueError("forbidden split or incomplete common day")
    lineage = feature_lineage(matched)
    return {
        "date": str(day),
        "split": split,
        "delivery_utc": [r[0] for r in lineage],
        "native_start_utc": [r[1] for r in lineage],
        "offset_minutes": [r[2] for r in lineage],
        "publish_utc": [r[3] for r in lineage],
        "signal_version": [r[4] for r in lineage],
        "signal_mw": [r[2].value for r in matched],
        "targets": [
            [energy(wind.value), price.value] for t, o, sig, wind, price in matched
        ],
        "target_version_utc": [
            [stamp(wind.version), stamp(price.version)]
            for t, o, sig, wind, price in matched
        ],
    }


def native_day(day, root, requests):
    """Decode one requested delivery date from exactly one response per source, even in weekly batches."""
    selected = {}
    anomalies = {}
    for source in SOURCES:
        candidates = [
            r
            for r in requests
            if r["source"] == source and r["first"] <= str(day) <= r["last"]
        ]
        if len(candidates) != 1:
            raise ValueError("missing or ambiguous covering request")
        selected[source], anomalies[source] = select(
            day, source, reopen(root, candidates[0])
        )
    return selected, anomalies


def probe_days(root, old):
    for dates, store, requests in (
        (list(map(date.fromisoformat, PREFLIGHT)), old, plan()),
        (SEVEN, root, pilot_plan()),
    ):
        for day in dates:
            native, issues = native_day(day, store, requests)
            rows = map_day(day, native)
            yield day, rows, issues


def audit_pilot(root, old):
    checked = []
    for d, rows, issues in probe_days(root, old):
        flags = blind_day(d, rows)
        starts = slots(d)
        checked.append(
            {
                "date": str(d),
                "previously_exposed": str(d) in PREFLIGHT,
                "expected_halves": len(starts),
                "selected_native_hours": len({r[2].key for r in rows}),
                "complete": flags.eligible_utc == starts
                and len(flags.known_version_times()) == len(starts),
                "offset_0": sum(r[1] == 0 for r in rows),
                "offset_30": sum(r[1] == 30 for r in rows),
                "matched_half_hours": len(rows),
                "coordinate_and_version_flags": issues,
                "feature_lineage_sha256": sha256(
                    canonical_bytes(feature_lineage(rows))
                ),
                "target_lineage_sha256": sha256(canonical_bytes(target_lineage(rows))),
                "blind_versions_sha256": sha256(canonical_bytes(flags.record())),
            }
        )
    return {
        "schema": "isobar.hour-start-feasibility/1.2",
        "days": checked,
        "complete": all(c["complete"] for c in checked),
        "test_score_reads": 0,
    }
