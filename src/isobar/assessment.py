"""Replay the bounded Phase 2 feasibility audit from published, target-free probe metadata."""

from datetime import date, timedelta
import json
from pathlib import Path

from .acquire import encode, once
from .calendar import instant, slots
from .freeze import FIRST_DAY, phase2_freeze, search_windows


def blocked_assessment(review_dir, blueprint, output):
    review_dir, blueprint, output = map(Path, (review_dir, blueprint, output))

    def read(name):
        return json.loads((review_dir / name).read_bytes())

    review = read("independent-review.json")
    ledger = read("source-ledger.json")
    scope = read("source-policy.json")
    if review["decision"] != "WITHHOLD_FIT_APPROVAL" or scope["status"] != "BLOCKED":
        raise ValueError(
            "bounded negative replay only; use the reviewed archive workflow for positive evidence"
        )
    if ledger["qualified_intervals"] or ledger["bulk_acquired"]:
        raise ValueError("unexpected data class")
    plan = read("preflight-requests.json")
    snapshot = max(
        instant(probe["retrieved_utc"]) for probe in ledger["probes"].values()
    )
    reg = read("access.json")
    if reg["exposed_days"] != plan["exposed_dates"] or reg["test_target_joins"] != 0:
        raise ValueError("preflight exposure ledger mismatch")
    search = search_windows(
        [],
        snapshot_utc=snapshot,
        exposed_days=[date.fromisoformat(d) for d in reg["exposed_days"]],
    )
    days = (date.fromisoformat(search["mature_calendar_end"]) - FIRST_DAY).days + 1
    denominators = {}
    for i in range(days):
        d = FIRST_DAY + timedelta(days=i)
        month = d.isoformat()[:7]
        tally = denominators.setdefault(
            month, {"days": 0, "expected_slots": 0, "qualified_slots": 0}
        )
        tally["days"] += 1
        tally["expected_slots"] += len(slots(d))
    coverage = {
        "schema": "isobar.negative-qualification/1",
        "interpretation": "Empty admitted mask after Gate A; unprobed dates have unknown raw coverage.",
        "days": days,
        "expected_slots": sum(v["expected_slots"] for v in denominators.values()),
        "monthly_denominators": denominators,
        "search": search,
    }
    cov = output / "coverage-audit.json"
    once(cov, encode(coverage))
    env = read("environment.json")
    parents = {
        "raw_and_vintage_manifest_sha256": review_dir / "source-ledger.json",
        "source_licence_and_attribution_register_sha256": review_dir
        / "source-policy.json",
        "coverage_audit_and_window_attempts_sha256": cov,
        "feature_availability_proof_manifest_sha256": review_dir / "feature-audit.json",
        "code_commit_and_dependency_lock_sha256": review_dir / "implementation.json",
        "all_known_exposed_dates_and_reviewer_attestation_sha256": review_dir
        / "access.json",
        "sealed_target_policy_and_access_ledger_sha256": review_dir / "access.json",
        "protocol_spec_sha256": blueprint / "RESEARCH-PROTOCOL.md",
    }
    frozen = phase2_freeze(
        blueprint / "protocol-template.json",
        search=search,
        metadata={
            "implementer": "ISOBAR Lead Engineer",
            "run_id": "p2-20261201",
            "timezone_database_and_runtime_versions": {
                "tzdb": env["tzdb"],
                "python": env["python"],
            },
            "optional_augmentation_enabled_and_reason": {
                "enabled": False,
                "reason": "Outside Phase 2",
            },
            "optional_comparator_identity_or_explicit_none": "none",
        },
        parents=parents,
    )
    if frozen["state"] != "INCOMPLETE_NO_FIT":
        raise ValueError("bounded feasibility report cannot issue a fit permit")
    once(output / "protocol-freeze.json", encode(frozen))
    return coverage, frozen
