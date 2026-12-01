"""Hour-start signal study v1.2. Auditor replays immutable sources; modeller sees only its signed three-split projection."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

from .calendar import cutoff, instant, slots
from .freeze import _stamp, _utc, canonical_bytes, sha256
from .recovery_acquire import req
from .recovery_data import select
from .recovery_freeze import (
    CLASS,
    SAFE_MODELSIDE,
    SIGNED_CHECKS as OLD_CHECKS,
    SnapshotDay,
    _file_digest,
    _is_digest,
    search_recovery_windows,
)

STUDY = "isobar.signal-freeze/1.2"
SEALED = "SEALED_FOR_PHASE2S_BASELINE_FIT"
PROTOCOL_SHA = "c6f3b20e3b5399bafea254ac00db9ec68f3a02e55a4b68b44b8bebc5ce8e977e"
BRIEF_SHA = "22379b0b903588f2b5f9edcebb37ce8bd6f01aa4b7e3160a6545a0ebd8451e98"
SIGNED_CHECKS = (OLD_CHECKS - {"hourly_archive_and_cutoff"}) | {
    "exact_hour_start_release_and_offsets",
    "transport_and_archive_completion",
}
REQUIRED_PARENTS = (
    "brief",
    "raw_manifest",
    "audit_calendar",
    "exposures",
    "rights",
    "features",
    "transport",
    "test_access",
    "implementation",
    "dependency_lock",
    "model_inputs",
)
OFFSET_FIELDS = ("delivery_utc", "native_start_utc", "offset_minutes", "publish_utc", "signal_version")


def search_signal_windows(days, *, snapshot_utc, exposed_days, coverage_start=None):
    """Run the unchanged v1.1 clock and thresholds, recording the successor evidence schema."""
    result = search_recovery_windows(
        days, snapshot_utc=snapshot_utc, exposed_days=exposed_days, coverage_start=coverage_start
    )
    result["schema"] = "isobar.signal-search/1.2"
    return result


def _signals(day, keys, trace, records):
    """Replay the constructed UTC floor-hour feature against selected immutable WINDFOR rows."""
    if len(trace) != len(keys):
        raise ValueError("Offset proof does not cover all mask keys")
    values = []
    for key, proof in zip(keys, trace):
        native = key.replace(minute=0, second=0, microsecond=0)
        offset = (key - native).seconds // 60
        selected = records.get(native)
        if (
            selected is None
            or selected.version > cutoff(day)
            or not isinstance(proof, list)
            or len(proof) != 7
        ):
            raise ValueError("Missing exact, pre-cutoff archived native version or trace")
        t, h, minutes, published, row_hash, body_hash, index = proof
        if (
            instant(t) != key
            or instant(h) != native
            or type(minutes) is not int
            or minutes != offset
            or offset not in (0, 30)
            or instant(published) != selected.version
            or row_hash != selected.row_sha256
            or body_hash != selected.body_sha256
            or type(index) is not int
            or index != selected.index
        ):
            raise ValueError("Constructed offset or WINDFOR row identity differs from archive")
        values.append((key, native, offset, selected.version, selected.row_sha256, selected.value))
    return values


def _verify_model_row(row, signals):
    if set(row) != {"date", "split", "targets", "target_version_utc", "signal_mw", *OFFSET_FIELDS}:
        raise ValueError("Unexpected feature or target projection column")
    columns = (*OFFSET_FIELDS, "signal_mw")
    if any(len(row[col]) != len(signals) for col in columns):
        raise ValueError("Signal column length mismatch")
    for i, expected in enumerate(signals):
        offset = row["offset_minutes"][i]
        value = row["signal_mw"][i]
        if type(offset) is not int or type(value) not in (int, float):
            raise ValueError("Invalid offset or forecast value")
        actual = (
            instant(row["delivery_utc"][i]),
            instant(row["native_start_utc"][i]),
            offset,
            instant(row["publish_utc"][i]),
            row["signal_version"][i],
            value,
        )
        if actual != expected:
            raise ValueError("Projected signal differs from audited offset version")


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
    replay = search_signal_windows(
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
    by_source_day = {}
    stored_receipts = {}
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
            request = rec["request"]
            first, last = map(date.fromisoformat, (request["first"], request["last"]))
            if request != req(source, first, last):
                raise ValueError("Noncanonical or incomplete archive request")
            stored_receipts[ref] = rec
            for ordinal in range(first.toordinal(), last.toordinal() + 1):
                coord = (source, date.fromordinal(ordinal))
                if coord in by_source_day:
                    raise ValueError("Ambiguous duplicate primary receipt coverage")
                by_source_day[coord] = ref

    rights = proof("rights")
    if rights.get("private_research_allowed") is not True or set(rights["sources"]) != expected_sources:
        raise ValueError("Source rights unqualified")
    transport = proof("transport")
    if (
        transport.get("archive_complete") is not True
        or not 0 < transport.get("elapsed_seconds", 0) <= 5400
        or transport.get("remaining_required_requests") != 0
        or transport.get("pilot_verified") is not True
    ):
        raise ValueError("Incomplete observed archive acquisition or missing measured transport proof")
    # A coverage search must not treat unfetched months as genuine market missingness.
    first, end = map(date.fromisoformat, (search["coverage_start"], search["mature_calendar_end"]))
    for ord_day in range(first.toordinal(), end.toordinal() + 1):
        if any((src, date.fromordinal(ord_day)) not in by_source_day for src in expected_sources):
            raise ValueError("Archive receipt coverage absent for a candidate source-day")
    features = proof("features")
    if (
        set(features["feature_families"]) != {"WINDFOR", "calendar", "horizon", "offset_minutes"}
        or features.get("mapping") != "floor_hour_utc"
        or features.get("no_target_lags") is not True
        or features.get("provider_interval_claim") is not False
    ):
        raise ValueError("Unsupported signal feature or provider interval claim")
    lineage = json.loads(obj(features["offset_lineage_sha256"]).read_bytes())
    keep = {}
    projected_dates = set().union(*(set(search["eligible_days"][s]) for s in SAFE_MODELSIDE))
    maskrows = [SnapshotDay.from_record(row) for row in coverage["days"] if row["eligible_utc"]]
    if set(lineage) != {str(m.day) for m in maskrows}:
        raise ValueError("Offset day mask differs from lineage")
    masks = {str(r.day): r for r in maskrows}
    cached = {}  # At most one source batch per feed; release old bytes while moving across days.
    model_targets = {}
    for ordinal in range(first.toordinal(), end.toordinal() + 1):
        day = date.fromordinal(ordinal)
        day_id = str(day)
        readings = {}
        for source in expected_sources:
            ref = by_source_day[source, day]
            rec = stored_receipts[ref]
            if source not in cached or cached[source][0] != ref:
                cached[source] = (ref, obj(rec["sha256"]).read_bytes())
            readings[source], _ = select(day, source, (rec, cached[source][1]))
        wind, price, forecast = readings["FUELHH"], readings["DISEBSP"], readings["WINDFOR"]
        # No test values are written, returned or forwarded to the modelling process.
        expected = tuple(
            k for k in slots(day) if k in wind and k in price and k.replace(minute=0) in forecast
        )
        if not expected and day_id not in masks:
            continue
        mask = masks.get(day_id)
        if (
            mask is None
            or mask.eligible_utc != expected
            or mask.wind_version_utc != tuple(wind[k].version for k in expected)
            or mask.price_version_utc != tuple(price[k].version for k in expected)
        ):
            raise ValueError("Outcome-blind keys or target version timestamps do not replay from source")
        sigs = _signals(day, expected, lineage[day_id], forecast)
        if day_id in projected_dates:
            keep[day_id] = sigs
            model_targets[day_id] = (
                [[wind[k].value / 400.0, price[k].value] for k in expected],
                [[wind[k].version, price[k].version] for k in expected],
            )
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
        for row in rows:
            _verify_model_row(row, keep[row["date"]])
            versions = [[instant(t) for t in pair] for pair in row["target_version_utc"]]
            if (row["targets"], versions) != model_targets[row["date"]]:
                raise ValueError("Projection targets differ from immutable model-side source versions")
    return manifest["projection_sha256"]


def signal_freeze(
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

    For approval use OpenSSH ``ssh-keygen -Y sign -f <reviewer key> -n isobar.phase2s.fit <receipt>``.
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
        issues.append("Approved Phase 2S brief hash is absent or incorrect")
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
        if record["decision"] != "APPROVE_PHASE2S_BASELINE_FIT" or record["candidate_sha256"] != candidate:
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
                "isobar.phase2s.fit",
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


def verify_signal_freeze(frozen, **inputs):
    """Auditor only. Return an external model-side anchor after full private-source and approval replay."""
    replay = signal_freeze(**inputs)
    if replay["state"] != SEALED or replay != frozen:
        raise ValueError("Incomplete or changed hour-start signal freeze")
    return sha256(canonical_bytes(replay))


def require_signal_permit(frozen, *, trusted_freeze_sha256):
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
        raise ValueError("No trusted Phase 2S fit permit")
    return trusted_freeze_sha256
