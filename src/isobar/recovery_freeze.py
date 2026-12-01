"""Study v1.1. Outcome-blind retrospective split search and independent baseline-fit permit."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from .calendar import STEP, cutoff, instant, slots
from .freeze import (
    BLOCKS,
    DAY,
    FIRST_DAY,
    _days,
    _mature_end,
    _season,
    _stamp,
    _utc,
    canonical_bytes,
    sha256,
)

STUDY = "isobar.recovery-freeze/1.1"
SEALED = "SEALED_FOR_PHASE2R_BASELINE_FIT"
CLASS = "retrospective_snapshot_experiment"
PROTOCOL_SHA = "32c478fa47a53a48fde5ad44152797d1d4c3d165b5f40e15a9d7d858ca15608b"
BRIEF_SHA = "6f94a5d39ac8f04e21dea4a16901fc5b718f24bb466fd68022e65231d4730139"
ORIGINAL_EXPOSED = {
    date(2018, 4, 17),
    date(2024, 1, 1),
    date(2024, 3, 31),
    date(2024, 10, 27),
    date(2025, 1, 15),
    date(2026, 11, 24),
}
SAFE_MODELSIDE = ("fit", "calibration", "validation")
SIGNED_CHECKS = {
    "hourly_archive_and_cutoff",
    "latest_snapshot_versions",
    "rights_and_source_scope",
    "stage_clocks_and_masks",
    "seeded_lineage_and_exposures",
    "private_projections_and_sealed_test",
    "implementation_revision_and_environment",
    "all_window_attempts",
}


@dataclass(frozen=True)
class SnapshotDay:
    """Auditor-only projection: no measured quantities. Input UTC slots have already passed feature checks.

    Timestamps are for the *selected immutable versions* of FUELHH and DISEBSP, respectively.
    DISEBSP creation time is a time-order constraint and cannot establish historical public availability.
    """

    day: date
    eligible_utc: tuple[datetime, ...]
    wind_version_utc: tuple[datetime | None, ...]
    price_version_utc: tuple[datetime | None, ...]

    def __post_init__(self):
        if type(self.day) is not date:
            raise ValueError("Expected local date")
        keys = tuple(_utc(v) for v in self.eligible_utc)
        if tuple(sorted(set(keys))) != keys or not set(keys).issubset(slots(self.day)):
            raise ValueError("Duplicate, unordered or invalid UTC slot")
        object.__setattr__(self, "eligible_utc", keys)
        for field in ("wind_version_utc", "price_version_utc"):
            values = tuple(_utc(v) if v is not None else None for v in getattr(self, field))
            if len(values) != len(keys):
                raise ValueError("Missing per-slot version column")
            object.__setattr__(self, field, values)

    def record(self):
        return {
            "day": str(self.day),
            **{
                field: [_stamp(v) if v is not None else None for v in getattr(self, field)]
                for field in ("eligible_utc", "wind_version_utc", "price_version_utc")
            },
        }

    @classmethod
    def from_record(cls, row):
        fields = ("eligible_utc", "wind_version_utc", "price_version_utc")
        if set(row) != {"day", *fields}:
            raise ValueError("Unexpected field in outcome-blind projection")
        return cls(
            date.fromisoformat(row["day"]),
            *[tuple(instant(v) if v is not None else None for v in row[k]) for k in fields],
        )

    def known_version_times(self):
        valid = []
        for key, g, p in zip(self.eligible_utc, self.wind_version_utc, self.price_version_utc):
            if g is not None and p is not None and min(g, p) >= key + STEP:
                valid.append(max(g, p))
        return sorted(valid)


def _layout(first, end, fit_min, cal_days, val_days, test_days):
    lengths = {
        "guard_1": 8,
        "calibration": cal_days,
        "guard_2": 8,
        "validation": val_days,
        "guard_3": 8,
        "test": test_days,
    }
    spans = {}
    cursor = end
    for key, n in reversed(lengths.items()):
        spans[key] = (cursor - (n - 1) * DAY, cursor)
        cursor -= n * DAY
    spans["fit"] = (first, cursor)
    return dict(reversed(spans.items()))


def _counts(first, last, clock, days):
    complete = []
    seasonal = defaultdict(lambda: [0, 0])
    rejected = Counter()
    expected = matched = longest = gap_max = streak = gap = 0
    for d in _days(first, last):
        n = len(slots(d))
        versions = days.get(d, ())
        count = bisect_right(versions, clock)
        expected += n
        matched += count
        full = count == n
        season = seasonal[_season(d)]
        season[0] += 1
        season[1] += int(full)
        if full:
            complete.append(str(d))
            streak += 1
            gap = 0
        else:
            if count < len(versions):
                rejected["known_version_after_stage"] += 1
            if len(versions) < n:
                rejected["missing_or_invalid_joint_slots"] += 1
            streak = 0
            gap += 1
        longest = max(longest, streak)
        gap_max = max(gap_max, gap)
    n = max(0, (last - first).days + 1)
    failed = []
    if n and 100 * matched < 95 * expected:
        failed.append("matched_slots_below_95pct")
    if n and 100 * len(complete) < 95 * n:
        failed.append("complete_days_below_95pct")
    failed.extend(
        f"{s}:season_below_90pct"
        for s, (size, usable) in seasonal.items()
        if size >= 14 and 100 * usable < 90 * size
    )
    stats = {
        "calendar_days": n,
        "complete_days": len(complete),
        "expected_slots": expected,
        "matched_slots": matched,
        "longest_complete_run": longest,
        "maximum_gap": gap_max,
        "season_calendar_complete": dict(seasonal),
        "rejected_day_reason_counts_overlapping": dict(rejected),
        "version_cutoff_utc": _stamp(clock),
    }
    return stats, complete, failed


def _attempt(tier, config, first, end, snapshot, days, exposed):
    fit_min, cal_days, val_days, test_days, longest = config
    spans = _layout(first, end, fit_min, cal_days, val_days, test_days)
    report = {
        "tier": tier,
        "anchor": str(end),
        "test_calendar_days": test_days,
        "ranges": {k: [str(a), str(b)] if a <= b else None for k, (a, b) in spans.items()},
        "blocks": {},
        "reasons": [],
    }
    reasons = report["reasons"]
    common = {}
    if (spans["fit"][1] - first).days + 1 < fit_min:
        reasons.append("insufficient_fit_duration")
    collisions = sorted(str(d) for d in exposed if spans["test"][0] <= d <= end)
    if collisions:
        reasons.append("exposed_test_date")
        report["exposed_overlap"] = collisions
    clocks = {
        "fit": cutoff(spans["calibration"][0]),
        "calibration": cutoff(spans["validation"][0]),
        "validation": snapshot,
        "test": snapshot,
    }
    for block in BLOCKS:
        stats, dates, failed = _counts(*spans[block], clocks[block], days)
        report["blocks"][block] = stats
        common[block] = dates
        reasons.extend(f"{block}:{r}" for r in failed)
    test = report["blocks"]["test"]
    if test["longest_complete_run"] < longest:
        reasons.append("insufficient_contiguous_test_days")
    if test["maximum_gap"] > 3:
        reasons.append("test_gap_exceeds_three")
    return report, common


def search_recovery_windows(days, *, snapshot_utc, exposed_days, coverage_start=None):
    """Try both regular sizes at every mature anchor before allowing the prespecified descriptive pilot.

    Stop on the first valid layout. At each tier stop when all sizes lack fit duration: every earlier
    anchor is strictly shorter. All evaluated anchors include actual counts even when they fail duration.
    A regular layout failing solely on test contamination cannot authorise a pilot.
    """
    snapshot = _utc(snapshot_utc)
    end = _mature_end(snapshot)
    start = max(FIRST_DAY, coverage_start or FIRST_DAY)
    exposed = ORIGINAL_EXPOSED | set(exposed_days)
    if type(start) is not date or any(type(x) is not date for x in exposed):
        raise ValueError("Invalid coverage or exposure date")
    versions = {}
    for row in days:
        if not isinstance(row, SnapshotDay) or row.day in versions:
            raise ValueError("Expected unique outcome-blind snapshot days")
        if start <= row.day <= end:
            versions[row.day] = row.known_version_times()
    report = {
        "schema": "isobar.recovery-search/1.1",
        "status": "BLOCKED",
        "snapshot_utc": _stamp(snapshot),
        "mature_calendar_end": str(end),
        "coverage_start": str(start),
        "exposed_days": sorted(map(str, exposed)),
        "attempts": [],
        "tier_stops": {},
        "selected_tier": None,
        "eligible_days": None,
        "boundaries": None,
        "ordered_utc_key_sha256": None,
        "inference_capacity": None,
    }
    exposure_only = False
    for tier, configs in [
        ("regular", [(365, 180, 90, 365, 180), (365, 180, 90, 240, 180)]),
        ("pilot", [(180, 120, 60, 90, 60)]),
    ]:
        if tier == "pilot" and exposure_only:
            report["tier_stops"][tier] = "withheld: regular window failed only from exposure"
            break
        anchor = end
        while anchor >= start:
            all_too_short = True
            for config in configs:
                a, common = _attempt(tier, config, start, anchor, snapshot, versions, exposed)
                report["attempts"].append(a)
                reasons = a["reasons"]
                all_too_short &= "insufficient_fit_duration" in reasons
                if reasons == ["exposed_test_date"]:
                    exposure_only = True
                if reasons:
                    continue
                n = len(common["test"])
                directional = config[3] == 365 and n / 20 >= 15 and n / 7 >= 30
                hashes = {}
                for key, dates in common.items():
                    dig = hashlib.sha256()
                    for d in dates:
                        for t in slots(date.fromisoformat(d)):
                            dig.update((_stamp(t) + "\n").encode())
                    hashes[key] = dig.hexdigest()
                report.update(
                    status="PASS",
                    selected_tier=("pilot_90" if tier == "pilot" else f"regular_{config[3]}"),
                    eligible_days=common,
                    boundaries=a["ranges"],
                    ordered_utc_key_sha256=hashes,
                    inference_capacity={
                        "tail_day_equivalents": n / 20,
                        "seven_day_block_equivalents": n / 7,
                        "directional_sample_minima_met": directional,
                        "descriptive_only": not directional,
                    },
                )
                report["tier_stops"][tier] = "first eligible layout"
                return report
            if all_too_short:
                report["tier_stops"][tier] = "every earlier anchor necessarily below minimum fit duration"
                break
            anchor = anchor.replace(day=1) - DAY
        else:
            report["tier_stops"][tier] = "no further mature anchor in coverage"
    return report


# The brief and release-review receipt bind the precise January/December scope. A new protocol needs a new freeze.
REQUIRED_PARENTS = (
    "brief",
    "raw_manifest",
    "audit_calendar",
    "exposures",
    "rights",
    "features",
    "test_access",
    "implementation",
    "dependency_lock",
    "model_inputs",
)


def _is_digest(s):
    return isinstance(s, str) and re.fullmatch(r"[a-f0-9]{64}", s) is not None


def _file_digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _check_bundle(search, parents, content):
    """Privileged auditor verifies exact raw receipts, split lineage and *only* three modelling projections."""
    snapshot = instant(search["snapshot_utc"])
    objects = parents.get("objects", {})
    seen = set()

    def obj(digest):
        if not _is_digest(digest) or digest not in objects:
            raise ValueError("Missing immutable evidence object")
        path = Path(objects[digest])
        if digest not in seen:
            if _file_digest(path) != digest:
                raise ValueError("Referenced evidence object hash mismatch")
            seen.add(digest)
        return path

    def proof(name):
        value = json.loads(content[name])
        refs = value["evidence_refs"]
        if value["status"] != "PASS" or not isinstance(refs, list) or not refs:
            raise ValueError(f"Missing reviewed {name} evidence")
        for ref in refs:
            obj(ref)
        return value

    coverage = json.loads(content["audit_calendar"])
    if set(coverage) != {"coverage_start", "snapshot_utc", "days", "search"}:
        raise ValueError("Unsafe audit calendar fields")
    exposure = json.loads(content["exposures"])
    registered = exposure["outcome_exposed_dates"]
    if set(registered) != set(search["exposed_days"]) or instant(exposure["registered_utc"]) > snapshot:
        raise ValueError("Scope or time of exposure registry does not match audit")
    replay = search_recovery_windows(
        (SnapshotDay.from_record(r) for r in coverage["days"]),
        snapshot_utc=instant(coverage["snapshot_utc"]),
        exposed_days=list(map(date.fromisoformat, registered)),
        coverage_start=date.fromisoformat(coverage["coverage_start"]),
    )
    if replay != search or replay != coverage["search"] or replay["status"] != "PASS":
        raise ValueError("Outcome-blind search replay mismatch")
    raw = json.loads(content["raw_manifest"])
    if (
        raw.get("evidence_class") != "real_provider_snapshot"
        or instant(raw["snapshot_utc"]) != snapshot
        or raw["coverage_start"] != search["coverage_start"]
    ):
        raise ValueError("Missing qualified real provider snapshot at fixed coverage start")
    expected_sources = {"WINDFOR", "FUELHH", "DISEBSP"}
    if set(raw["receipt_sha256"]) != expected_sources:
        raise ValueError("Incomplete raw source set")
    for source, refs in raw["receipt_sha256"].items():
        if not isinstance(refs, list) or not refs:
            raise ValueError("Missing raw receipts")
        for ref in refs:
            rec = json.loads(obj(ref).read_bytes())
            if (
                rec["request"]["source"] != source
                or rec["capture"]
                not in ("browser_download", "browser_download_first_local_observation", "http_body")
                or instant(rec["retrieved_utc"]) > snapshot
                or rec["body_bytes"] <= 0
                or obj(rec["sha256"]).stat().st_size != rec["body_bytes"]
            ):
                raise ValueError("Ineligible raw source receipt")
    rights = proof("rights")
    if rights.get("private_research_allowed") is not True or set(rights["sources"]) != expected_sources:
        raise ValueError("Source rights unqualified")
    features = proof("features")
    if (
        set(features["feature_families"]) != {"WINDFOR", "calendar", "horizon"}
        or features.get("hour_interval_semantics_verified") is not True
        or features.get("no_target_lags") is not True
    ):
        raise ValueError("Unsupported feature family or unverified hourly interval semantics")
    access = proof("test_access")
    if (
        access.get("test_target_joins") != 0
        or access.get("modeller_can_read_test_targets") is not False
        or access.get("test_range") != search["boundaries"]["test"]
    ):
        raise ValueError("Test-target separation failed")
    implementation = json.loads(content["implementation"])
    if not re.fullmatch("[a-f0-9]{40}", implementation["code_commit"]) or implementation[
        "dependency_lock_sha256"
    ] != sha256(content["dependency_lock"]):
        raise ValueError("Code revision or dependency lock mismatch")
    manifest = json.loads(content["model_inputs"])
    projections = parents.get("projections", {})
    if set(projections) != set(SAFE_MODELSIDE) or set(manifest["projection_sha256"]) != set(SAFE_MODELSIDE):
        raise ValueError("Only fit, calibration and validation projections are permitted")
    if manifest["ordered_utc_key_sha256"] != search["ordered_utc_key_sha256"]:
        raise ValueError("Model dates/key order differ from search")
    for split, path in projections.items():
        if Path(path).is_symlink():
            raise ValueError("Unexpected model projection symlink")
        body = Path(path).read_bytes()
        if sha256(body) != manifest["projection_sha256"][split]:
            raise ValueError("Projection hash mismatch")
        rows = json.loads(body)
        if [r["date"] for r in rows] != search["eligible_days"][split] or any(
            r["split"] != split for r in rows
        ):
            raise ValueError("Projection differs from common eligible dates")
    return manifest["projection_sha256"]


def recovery_freeze(
    *,
    search,
    protocol_path,
    parents,
    metadata,
    approval=None,
    trusted_approval_sha256=None,
    signature=None,
    trusted_signers=None,
    trusted_signers_sha256=None,
    verification_utc=None,
):
    """Create an explicit negative freeze, a candidate awaiting countersignature, or an approved fit permit.

    For approval use OpenSSH ``ssh-keygen -Y sign -f <reviewer key> -n isobar.phase2r.fit <receipt>``.
    The audit authority supplies the digest of its allowed-signers file outside the run. The public-key
    file, detached signature and exact receipt are auditor inputs only. The modeller receives a pinned
    digest of the final permit. No checkout keys or operating-system identities are inferred.
    """
    issues = []
    allowed_metadata = {"run_id", "implementer", "python", "tzdb", "protocol_sha256"}
    if not set(metadata) <= allowed_metadata:
        issues.append("Unexpected freeze metadata field")
    safe_metadata = {k: v for k, v in metadata.items() if k in allowed_metadata and isinstance(v, str)}
    state = {
        "schema": STUDY,
        "state": "INCOMPLETE_NO_FIT",
        "evidence_class": CLASS,
        "snapshot_utc": search.get("snapshot_utc"),
        "selected_tier": search.get("selected_tier"),
        "boundaries": search.get("boundaries"),
        "eligible_days": search.get("eligible_days"),
        "projection_sha256": {},
        "parent_sha256": {},
        "protocol_sha256": None,
        "search_sha256": sha256(canonical_bytes(search)),
        "metadata": safe_metadata,
        "candidate_sha256": None,
        "signed_review": None,
        "issues": issues,
    }
    if search.get("status") != "PASS":
        issues.append("No qualified chronological window")
    try:
        protocol = Path(protocol_path).read_bytes()
        state["protocol_sha256"] = sha256(protocol)
        if (
            metadata.get("protocol_sha256") != state["protocol_sha256"]
            or state["protocol_sha256"] != PROTOCOL_SHA
        ):
            raise ValueError("Protocol digest differs from registered amendment")
    except (OSError, TypeError, ValueError) as err:
        issues.append(str(err))
    for k in ("run_id", "implementer", "python", "tzdb"):
        if not isinstance(metadata.get(k), str) or not metadata[k].strip():
            issues.append("Missing metadata: " + k)
    content = {}
    for name in REQUIRED_PARENTS:
        try:
            payload = Path(parents[name]).read_bytes()
            if not payload:
                raise ValueError("empty")
            state["parent_sha256"][name] = sha256(payload)
            content[name] = payload
        except (KeyError, OSError, TypeError, ValueError):
            issues.append("Missing immutable parent: " + name)
    if state["parent_sha256"].get("brief") != BRIEF_SHA:
        issues.append("Approved Phase 2R brief hash is absent or incorrect")
    if not issues:
        try:
            state["projection_sha256"] = _check_bundle(search, parents, content)
        except (KeyError, OSError, TypeError, AttributeError, ValueError) as err:
            issues.append("Private lineage replay failed: " + str(err))
    if issues:
        return state
    candidate = sha256(canonical_bytes(state))
    state["candidate_sha256"] = candidate
    if not all((approval, trusted_approval_sha256, signature, trusted_signers, trusted_signers_sha256)):
        issues.append("Independent signed receipt and external trust anchors required")
        return state
    try:
        receipt = Path(approval).read_bytes()
        signer_digest = _file_digest(trusted_signers)
        if sha256(receipt) != trusted_approval_sha256 or signer_digest != trusted_signers_sha256:
            raise ValueError("Trusted approval or signers digest mismatch")
        record = json.loads(receipt)
        principal = record["reviewer"]
        if record["decision"] != "APPROVE_PHASE2R_BASELINE_FIT" or record["candidate_sha256"] != candidate:
            raise ValueError("Receipt covers a different study or candidate")
        if (
            set(record["passed_checks"]) != SIGNED_CHECKS
            or not re.fullmatch(r"[A-Za-z0-9@._-]{1,100}", principal)
            or principal.casefold() == metadata["implementer"].strip().casefold()
        ):
            raise ValueError("Incomplete or non-independent review")
        approved = instant(record["approved_at_utc"])
        current = _utc(verification_utc) if verification_utc else datetime.now(UTC)
        if not instant(state["snapshot_utc"]) <= approved <= current:
            raise ValueError("Invalid approval time")
        verified = subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "verify",
                "-f",
                str(trusted_signers),
                "-I",
                principal,
                "-n",
                "isobar.phase2r.fit",
                "-s",
                str(signature),
            ],
            input=receipt,
            capture_output=True,
            timeout=10,
            check=False,
        )
        if verified.returncode:
            raise ValueError("Detached review signature verification failed")
    except (KeyError, OSError, TypeError, ValueError, subprocess.TimeoutExpired) as err:
        issues.append("Review rejected: " + str(err))
        return state
    state["signed_review"] = {
        "reviewer": principal,
        "approved_at_utc": _stamp(approved),
        "receipt_sha256": sha256(receipt),
        "signature_sha256": _file_digest(signature),
        "allowed_signers_sha256": signer_digest,
    }
    state["state"] = SEALED
    return state


def verify_recovery_freeze(frozen, **inputs):
    """Auditor only. Return an external model-side anchor after full private-source and approval replay."""
    replay = recovery_freeze(**inputs)
    if replay["state"] != SEALED or replay != frozen:
        raise ValueError("Incomplete or changed recovery freeze")
    return sha256(canonical_bytes(replay))


def require_recovery_permit(frozen, *, trusted_freeze_sha256):
    """Modeller only. No filesystem access; the model reader has no path to the auditor vault."""
    if (
        frozen.get("schema") != STUDY
        or frozen.get("state") != SEALED
        or frozen.get("evidence_class") != CLASS
        or frozen.get("issues") != []
        or not frozen.get("signed_review")
        or set(frozen.get("projection_sha256", {})) != set(SAFE_MODELSIDE)
        or not _is_digest(trusted_freeze_sha256)
        or sha256(canonical_bytes(frozen)) != trusted_freeze_sha256
    ):
        raise ValueError("No trusted Phase 2R fit permit")
    return trusted_freeze_sha256
