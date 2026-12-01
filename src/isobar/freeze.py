"""Outcome-blind calendar selection and evidence-bound Phase 2 fit authorisation."""

from __future__ import annotations

import copy
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, UTC
from pathlib import Path
from .calendar import LONDON, STEP, cutoff, maturity as _deadline, slots as _slots


DAY = timedelta(days=1)
FIRST_DAY = date(2024, 1, 1)
LAST_DAY = date(2026, 11, 29)
KNOWN_EXPOSED = {date(2025, 1, 15)}
TEMPLATE_DIGEST = "62f70f2d3c5eb0131fe87149c23d01c2a87221900b728ea4871536d5b87c0775"
SPEC_DIGEST = "9589e33524d628669040c6ad941b80d0e6d78b75487744a85d4a9088bb22cab8"
BLOCKS = ("fit", "calibration", "validation", "test")
REVIEW_CHECKS = {
    "source_rights",
    "release_vintages",
    "population_crosswalk",
    "random_row_lineage",
    "late_negative_duplicate_cases",
    "calendar_and_maturity",
    "hashes",
    "sealed_test_access",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def canonical_bytes(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def _utc(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware")
    return value.astimezone(UTC)


def _stamp(value):
    return _utc(value).isoformat().replace("+00:00", "Z")


def _parse(value):
    return _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


def _days(start, end):
    return (start + i * DAY for i in range((end - start).days + 1))


@dataclass(frozen=True)
class DayMask:
    """Auditor projection. Every key is already jointly eligible across all mandatory inputs and labels.

    latest_label_release is the maximum selected release over both targets and the listed slots.
    vintage_proven_through is the minimum right endpoint of authoritative target-history coverage
    over those slots and targets. It is distinct from today's retrieval or a release timestamp.
    No outcome, price, generation, probability, model score or observed measurement is accepted.
    """

    day: date
    eligible_utc: tuple[datetime, ...]
    latest_label_release: datetime | None
    vintage_proven_through: datetime | None

    def __post_init__(self):
        if type(self.day) is not date:
            raise ValueError("Invalid local delivery date")
        keys = tuple(_utc(v) for v in self.eligible_utc)
        if keys != tuple(sorted(set(keys))) or not set(keys).issubset(_slots(self.day)):
            raise ValueError("Duplicate, unordered or non-calendar delivery key")
        object.__setattr__(self, "eligible_utc", keys)
        for key in ("latest_label_release", "vintage_proven_through"):
            if getattr(self, key) is not None:
                object.__setattr__(self, key, _utc(getattr(self, key)))

    def record(self):
        return {
            "day": self.day.isoformat(),
            "eligible_utc": [_stamp(t) for t in self.eligible_utc],
            "latest_label_release": _stamp(self.latest_label_release)
            if self.latest_label_release
            else None,
            "vintage_proven_through": _stamp(self.vintage_proven_through)
            if self.vintage_proven_through
            else None,
        }

    @classmethod
    def from_record(cls, obj):
        if set(obj) != {"day", "eligible_utc", "latest_label_release", "vintage_proven_through"}:
            raise ValueError("Unexpected or missing field in outcome-blind day mask")
        return cls(
            date.fromisoformat(obj["day"]),
            tuple(_parse(v) for v in obj["eligible_utc"]),
            _parse(obj["latest_label_release"]) if obj["latest_label_release"] else None,
            _parse(obj["vintage_proven_through"]) if obj["vintage_proven_through"] else None,
        )


def _mature_end(snapshot):
    possible = snapshot.astimezone(LONDON).date() - 7 * DAY
    return min(LAST_DAY, possible if _deadline(possible) <= snapshot else possible - DAY)


def _bounds(start, end, test_days):
    ranges = {}
    cursor = end
    for key, n in [
        ("test", test_days),
        ("guard_3", 8),
        ("validation", 90),
        ("guard_2", 8),
        ("calibration", 180),
        ("guard_1", 8),
    ]:
        beg = cursor - (n - 1) * DAY
        ranges[key] = (beg, cursor)
        cursor = beg - DAY
    ranges["fit"] = (start, cursor)
    return dict(reversed(ranges.items()))


def _season(d):
    return (
        f"{d.year + (d.month == 12)}-DJF"
        if d.month in (12, 1, 2)
        else f"{d.year}-" + ("MAM" if d.month <= 5 else "JJA" if d.month <= 8 else "SON")
    )


def _accepted_slots(row, snapshot, stage_clock):
    if row is None or not row.eligible_utc:
        return 0, "no_joint_slots"
    deadline = _deadline(row.day)
    if row.latest_label_release is None or row.vintage_proven_through is None:
        return 0, "unknown_vintage_or_release"
    if not deadline <= row.vintage_proven_through <= snapshot:
        return 0, "insufficient_or_future_vintage_evidence"
    if not row.eligible_utc[-1] + STEP <= row.latest_label_release <= deadline:
        return 0, "label_release_outside_vintage"
    if deadline > stage_clock or row.latest_label_release > stage_clock:
        return 0, "immature_at_stage_clock"
    return len(row.eligible_utc), None


def _block(rows, span, snapshot, stage_clock):
    complete = []
    seasons = defaultdict(lambda: [0, 0])
    excluded = defaultdict(int)
    matched = expected = streak = gap = max_run = max_gap = 0
    for d in _days(*span):
        total = len(_slots(d))
        eligible, reason = _accepted_slots(rows.get(d), snapshot, stage_clock)
        full = eligible == total
        expected += total
        matched += eligible
        bucket = seasons[_season(d)]
        bucket[0] += 1
        bucket[1] += int(full)
        if full:
            complete.append(d.isoformat())
            streak += 1
            gap = 0
        else:
            excluded[reason or "incomplete_joint_slots"] += 1
            gap += 1
            streak = 0
        max_run, max_gap = max(max_run, streak), max(max_gap, gap)
    n = (span[1] - span[0]).days + 1
    failures = []
    if 100 * matched < 95 * expected:
        failures.append("matched_half_hours_below_95pct")
    if 100 * len(complete) < 95 * n:
        failures.append("complete_days_below_95pct")
    failures.extend(
        f"{key}:complete_days_below_90pct"
        for key, (size, count) in seasons.items()
        if size >= 14 and 100 * count < 90 * size
    )
    return (
        {
            "calendar_days": n,
            "expected_slots": expected,
            "matched_slots": matched,
            "complete_days": len(complete),
            "seasons_calendar_complete": dict(seasons),
            "longest_complete_run": max_run,
            "max_gap": max_gap,
            "excluded_days": dict(excluded),
            "stage_clock_utc": _stamp(stage_clock),
        },
        complete,
        failures,
    )


def search_windows(days, *, snapshot_utc, exposed_days, coverage_start=None):
    """Search the fixed calendar using time keys and outcome-blind flags. Exposures invalidate whole windows."""
    snapshot = _utc(snapshot_utc)
    start = max(FIRST_DAY, coverage_start or FIRST_DAY)
    exposures = KNOWN_EXPOSED.union(exposed_days)
    if any(type(d) is not date for d in exposures) or type(start) is not date:
        raise ValueError("Expected local calendar dates")
    rows = {}
    for day in days:
        if not isinstance(day, DayMask) or day.day in rows:
            raise ValueError("Only unique outcome-blind DayMask rows are accepted")
        rows[day.day] = day
    anchor = _mature_end(snapshot)
    report = {
        "schema": "isobar.split-search/1",
        "status": "BLOCKED",
        "snapshot_utc": _stamp(snapshot),
        "coverage_start": start.isoformat(),
        "mature_calendar_end": anchor.isoformat(),
        "exposed_days": sorted(d.isoformat() for d in exposures),
        "attempts": [],
        "boundaries": None,
        "eligible_days": None,
        "ordered_utc_key_sha256": None,
        "inference_capacity": None,
    }
    while anchor >= start:
        insufficient_fit = 0
        for n in (365, 240):
            bounds = _bounds(start, anchor, n)
            failures = []
            attempt = {
                "anchor": anchor.isoformat(),
                "test_calendar_days": n,
                "ranges": {
                    k: [a.isoformat(), b.isoformat()] if a <= b else None for k, (a, b) in bounds.items()
                },
                "reasons": failures,
                "blocks": {},
                "fit_calendar_days": max(0, (bounds["fit"][1] - start).days + 1),
            }
            report["attempts"].append(attempt)
            if attempt["fit_calendar_days"] < 365:
                failures.append("fit_shorter_than_365_days")
                insufficient_fit += 1
                continue
            overlap = [
                x
                for x in report["exposed_days"]
                if bounds["test"][0].isoformat() <= x <= anchor.isoformat()
            ]
            if overlap:
                failures.append("test_includes_preexposed_dates")
                attempt["exposed_overlap"] = overlap
            calendars = {}
            for i, name in enumerate(BLOCKS):
                stage_clock = snapshot if name == "test" else cutoff(bounds[BLOCKS[i + 1]][0])
                stats, calendars[name], failed = _block(rows, bounds[name], snapshot, stage_clock)
                attempt["blocks"][name] = stats
                failures.extend(name + ":" + reason for reason in failed)
            test = attempt["blocks"]["test"]
            if test["longest_complete_run"] < 180:
                failures.append("test_complete_run_shorter_than_180_days")
            if test["max_gap"] > 3:
                failures.append("test_gap_longer_than_3_days")
            if not failures:
                m = test["complete_days"]
                # Each complete-day set reconstructs every ordered UTC key, including both DST folds.
                key_hashes = {}
                for name, dates in calendars.items():
                    digest = hashlib.sha256()
                    for d in dates:
                        for slot in _slots(date.fromisoformat(d)):
                            digest.update((_stamp(slot) + "\n").encode())
                    key_hashes[name] = digest.hexdigest()
                report.update(
                    ordered_utc_key_sha256=key_hashes,
                    status="PASS",
                    boundaries={k: [x.isoformat() for x in v] for k, v in bounds.items()},
                    eligible_days=calendars,
                    inference_capacity={
                        "tail_day_equivalents": m / 20,
                        "seven_day_block_equivalents": m / 7,
                        "directional_sample_minima_met": n == 365 and m / 20 >= 15 and m / 7 >= 30,
                        "fallback_descriptive_only": n == 240,
                    },
                )
                return report
        if insufficient_fit == 2:
            break  # Every earlier anchor has still fewer fit days; no admissible layout remains.
        anchor = anchor.replace(day=1) - DAY
    return report


def _check_parents(parent_data, search, snapshot, objects):
    """Verify that all split artifacts refer to exactly the same independently replayed projection."""

    def read(field):
        return json.loads(parent_data[field + "_sha256"])

    verified_objects = set()

    def verify_objects(refs):
        if not isinstance(refs, list) or not refs:
            raise ValueError("Source or proof object references missing")
        for digest in refs:
            if not isinstance(digest, str) or len(digest) != 64 or digest not in objects:
                raise ValueError("Unresolved immutable object reference")
            if digest in verified_objects:
                continue
            # Stream each object. A qualified archive need not fit in memory.
            with Path(objects[digest]).open("rb") as handle:
                actual = hashlib.file_digest(handle, "sha256").hexdigest()
            if actual != digest:
                raise ValueError("Immutable evidence object hash mismatch")
            verified_objects.add(digest)

    audit = read("coverage_audit_and_window_attempts")
    if set(audit) != {"days", "coverage_start", "snapshot_utc", "exposed_days", "search"}:
        raise ValueError("Unexpected coverage audit fields")
    replay = search_windows(
        (DayMask.from_record(row) for row in audit["days"]),
        snapshot_utc=_parse(audit["snapshot_utc"]),
        exposed_days=[date.fromisoformat(d) for d in audit["exposed_days"]],
        coverage_start=date.fromisoformat(audit["coverage_start"]),
    )
    if replay != audit["search"] or replay != search or replay["status"] != "PASS":
        raise ValueError("Calendar search does not replay to identical qualified window")
    if (
        read("ordered_eligible_days_keys")
        != {"days": search["eligible_days"], "ordered_utc_key_sha256": search["ordered_utc_key_sha256"]}
        or read("split_boundaries") != search["boundaries"]
    ):
        raise ValueError("Eligible day keys or boundaries differ from the audited calendar")
    exposed = read("all_known_exposed_dates_and_reviewer_attestation")
    if (
        exposed["exposed_days"] != search["exposed_days"]
        or not isinstance(exposed["attested_by"], str)
        or not exposed["attested_by"].strip()
    ):
        raise ValueError("Exposure attestation differs from search")
    access = read("sealed_target_policy_and_access_ledger")
    if (
        access.get("test_target_joins") != 0
        or access.get("modeller_can_read_test_targets") is not False
        or access.get("status") != "SEALED"
        or access.get("test_range") != search["boundaries"]["test"]
    ):
        raise ValueError("Test-target access ledger failed")
    provenance = read("raw_and_vintage_manifest")
    if (
        provenance.get("evidence_class") != "qualified_real_archive"
        or _parse(provenance["snapshot_utc"]) != snapshot
        or provenance.get("coverage_start") != search["coverage_start"]
        or not provenance.get("sources")
    ):
        raise ValueError("A qualified real archive at this snapshot is required")
    sources = provenance["sources"]
    if not isinstance(sources, dict) or not {"forecast", "outturn", "price"} <= sources.keys():
        raise ValueError("Raw/vintage evidence required for forecast, outturn and price")
    for source in sources.values():
        verify_objects(source["raw_sha256s"])
        verify_objects(source["vintage_proof_sha256s"])
    for key in (
        "source_licence_and_attribution_register",
        "qualified_population_crosswalk",
        "feature_availability_proof_manifest",
    ):
        proof = read(key)
        if proof.get("status") != "PASS":
            raise ValueError(f"Missing qualification evidence for {key}")
        verify_objects(proof["evidence_refs"])
    transforms = read("transform_feature_and_model_manifests")
    if (
        transforms.get("fit_scope") != "fit_only"
        or transforms.get("fit_range") != search["boundaries"]["fit"]
    ):
        raise ValueError("Feature and transform fit scope differs from frozen fit block")
    verify_objects(transforms["evidence_refs"])
    env = read("code_commit_and_dependency_lock")
    commit = env.get("code_commit", "")
    if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
        raise ValueError("Full Git revision required")
    lockhash = env.get("dependency_lock_sha256", "")
    if len(lockhash) != 64 or any(c not in "0123456789abcdef" for c in lockhash):
        raise ValueError("Dependency lock digest required")
    return lockhash


def phase2_freeze(
    template_path,
    *,
    search,
    metadata,
    parents,
    approval=None,
    trusted_approval_sha256=None,
    verification_utc=None,
):
    """Build a private candidate or reviewer-approved fit freeze. No self-approval via the document.

    ``parents`` maps the exact *_sha256 field names to local files. dependency_lock is an extra input
    file verified against the code/lock parent. objects maps referenced SHA-256s to exact private files. The review receipt and its trusted SHA-256 must arrive
    independently: possession of an unsigned local candidate cannot authorise fitting.
    """
    template = Path(template_path).read_bytes()
    if sha256(template) != TEMPLATE_DIGEST:
        raise ValueError("Immutable protocol template differs from approved Git revision")
    result = json.loads(template)
    fields = result["freeze_before_fit"]
    result["state"] = "INCOMPLETE_NO_FIT"
    issues = []
    result["freeze_review"] = {"candidate_sha256": None, "approval_sha256": None, "issues": issues}
    if search.get("status") != "PASS":
        issues.append("No qualified outcome-blind calendar window")
    fields["actual_fit_guard_calibration_validation_test_ranges"] = copy.deepcopy(search.get("boundaries"))
    fields["source_snapshot_utc"] = search.get("snapshot_utc")
    for key in (
        "run_id",
        "timezone_database_and_runtime_versions",
        "optional_augmentation_enabled_and_reason",
        "optional_comparator_identity_or_explicit_none",
    ):
        if not metadata.get(key):
            issues.append(f"Mandatory metadata unavailable: {key}")
        else:
            fields[key] = copy.deepcopy(metadata[key])
    implementer = metadata.get("implementer")
    if not isinstance(implementer, str) or not implementer.strip():
        issues.append("Named implementing engineer required")
    if fields["optional_comparator_identity_or_explicit_none"] != "none":
        issues.append("Optional comparator disabled during Phase 2")
    augment = fields["optional_augmentation_enabled_and_reason"]
    if not isinstance(augment, dict) or augment.get("enabled") is not False or not augment.get("reason"):
        issues.append("Optional augmentation must be explicitly disabled during Phase 2")
    versions = fields["timezone_database_and_runtime_versions"]
    if not isinstance(versions, dict) or not all(
        isinstance(versions.get(k), str) and versions[k].strip() for k in ("tzdb", "python")
    ):
        issues.append("Exact timezone database and Python versions required")
    data = {}
    for key in fields:
        if not key.endswith("_sha256"):
            continue
        try:
            content = Path(parents[key]).read_bytes()
            if not content:
                raise ValueError("empty file")
        except (KeyError, OSError, TypeError, ValueError):
            issues.append(f"Missing or unreadable evidence bytes: {key}")
            continue
        fields[key] = sha256(content)
        data[key] = content
    if fields["protocol_spec_sha256"] != SPEC_DIGEST:
        issues.append("Research specification differs from approved Git revision or is unavailable")
    if not issues:
        try:
            expected_lock = _check_parents(
                data, search, _parse(fields["source_snapshot_utc"]), parents.get("objects", {})
            )
            if sha256(Path(parents["dependency_lock"]).read_bytes()) != expected_lock:
                raise ValueError("Dependency lock bytes differ from manifest")
        except (KeyError, OSError, TypeError, AttributeError, ValueError) as exc:
            issues.append("Parent verification failed: " + str(exc))
    if issues:
        return result
    candidate = {"template_sha256": TEMPLATE_DIGEST, "fields": fields, "implementer": implementer}
    digest = sha256(canonical_bytes(candidate))
    result["freeze_review"]["candidate_sha256"] = digest
    if not approval or not trusted_approval_sha256:
        issues.append("Independent review receipt and out-of-band approval digest required")
        return result
    try:
        review_bytes = Path(approval).read_bytes()
        if sha256(review_bytes) != trusted_approval_sha256:
            raise ValueError("Mismatch against trusted review digest")
        review = json.loads(review_bytes)
        if (
            review.get("decision") != "APPROVE_REAL_BASELINE_FIT"
            or review.get("candidate_sha256") != digest
        ):
            raise ValueError("Review receipt does not approve this exact candidate")
        reviewer = review["reviewer"].strip()
        if not reviewer or reviewer.casefold() == implementer.strip().casefold():
            raise ValueError("Implementer cannot independently approve own fit")
        if set(review["passed_checks"]) != REVIEW_CHECKS:
            raise ValueError("Incomplete independent review")
        approved = _parse(review["approved_at_utc"])
        check_time = _utc(verification_utc) if verification_utc is not None else datetime.now(UTC)
        if not _parse(fields["source_snapshot_utc"]) <= approved <= check_time:
            raise ValueError("Review time precedes snapshot or exceeds audit clock")
    except (KeyError, OSError, TypeError, AttributeError, ValueError) as exc:
        issues.append("Review rejected: " + str(exc))
        return result
    fields["reviewer_and_approval_timestamp_utc"] = {
        "reviewer": reviewer,
        "approved_at_utc": _stamp(approved),
    }
    result["freeze_review"]["approval_sha256"] = trusted_approval_sha256
    result["state"] = "SEALED_FOR_PHASE2_BASELINE_FIT"
    return result


def verify_freeze(frozen, template_path, **inputs):
    """Independent auditor only: reopen private evidence and issue the target-free fit digest."""
    replay = phase2_freeze(template_path, **inputs)
    if replay["state"] != "SEALED_FOR_PHASE2_BASELINE_FIT" or replay != frozen:
        raise ValueError("Real fitting blocked: freeze is incomplete or immutable lineage has changed")
    return sha256(canonical_bytes(replay))


def require_fit_permit(frozen, *, trusted_freeze_sha256):
    """Modeller-side gate. The trusted digest comes from the independent auditor, outside the run.

    Modelling workers receive only this approved manifest and their fit/calibration/validation
    projection. They have no reason to mount the market vault or the unscored test targets.
    """
    actual = sha256(canonical_bytes(frozen))
    if (
        not trusted_freeze_sha256
        or actual != trusted_freeze_sha256
        or frozen.get("state") != "SEALED_FOR_PHASE2_BASELINE_FIT"
        or frozen.get("freeze_review", {}).get("issues") != []
        or not frozen.get("freeze_review", {}).get("approval_sha256")
        or not frozen.get("freeze_review", {}).get("candidate_sha256")
        or not frozen.get("freeze_before_fit", {}).get("reviewer_and_approval_timestamp_utc")
        or frozen["freeze_before_fit"].get("protocol_spec_sha256") != SPEC_DIGEST
        or any(value is None for value in frozen["freeze_before_fit"].values())
    ):
        raise ValueError("Fit permit absent or untrusted")
    return actual
