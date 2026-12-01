"""No market values or real approval. Detached test keys exist only in a short-lived temporary directory."""

import copy
import json
import subprocess
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from isobar import recovery_freeze as r
from isobar.calendar import cutoff, slots

DAY = timedelta(days=1)
SNAP = datetime(2026, 11, 20, 14, tzinfo=UTC)
END = date(2026, 11, 13)
BEGIN = date(2024, 1, 1)
BRIEF = Path(__file__).resolve().parents[1] / "docs/briefs/PHASE-2R-ENGINEER.md"


def synthetic(d):
    keys = slots(d)
    return r.SnapshotDay(
        d, keys, tuple(key + timedelta(hours=1) for key in keys), tuple(key + DAY for key in keys)
    )


def search(days, exposed=(), start=BEGIN):
    return r.search_recovery_windows(days, snapshot_utc=SNAP, exposed_days=exposed, coverage_start=start)


class RecoverySearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {d: synthetic(d) for d in r._days(BEGIN, END)}

    def test_regular_preference_guards_dst_and_fallback(self):
        preferred = search(self.rows.values())
        self.assertEqual(preferred["selected_tier"], "regular_365")
        span = preferred["boundaries"]
        previous = None
        for name, (left, right) in span.items():
            lo, hi = date.fromisoformat(left), date.fromisoformat(right)
            if previous:
                self.assertEqual(lo, previous + DAY)
            if name.startswith("guard"):
                self.assertEqual((hi - lo).days + 1, 8)
            previous = hi
        self.assertEqual(
            [len(preferred["eligible_days"][k]) for k in ("calibration", "validation", "test")],
            [180, 90, 365],
        )
        self.assertFalse(preferred["inference_capacity"]["descriptive_only"])
        early_exposure = date.fromisoformat(span["test"][0]) + DAY
        fallback = search(self.rows.values(), [early_exposure])
        self.assertEqual(fallback["selected_tier"], "regular_240")
        self.assertTrue(fallback["inference_capacity"]["descriptive_only"])
        self.assertIn("exposed_test_date", fallback["attempts"][0]["reasons"])
        self.assertEqual(
            preferred["attempts"][0]["blocks"]["fit"]["version_cutoff_utc"],
            r._stamp(cutoff(date.fromisoformat(span["calibration"][0]))),
        )

    def test_month_end_before_pilot_and_pilot_has_sixty_validation_origins(self):
        recentgap = {d: row for d, row in self.rows.items() if d <= END - 4 * DAY}
        shifted = search(recentgap.values())
        self.assertEqual(
            [(i["anchor"], i["test_calendar_days"]) for i in shifted["attempts"]][:3],
            [(str(END), 365), (str(END), 240), ("2026-10-31", 365)],
        )
        self.assertIn("test_gap_exceeds_three", shifted["attempts"][0]["reasons"])
        start = END - 479 * DAY
        pilot = search(self.rows.values(), start=start)
        self.assertEqual(pilot["selected_tier"], "pilot_90")
        self.assertTrue(pilot["inference_capacity"]["descriptive_only"])
        self.assertEqual([len(pilot["eligible_days"][k]) for k in r.BLOCKS], [186, 120, 60, 90])
        self.assertEqual([i["tier"] for i in pilot["attempts"]], ["regular", "regular", "pilot"])
        self.assertEqual(pilot["inference_capacity"]["tail_day_equivalents"], 4.5)

    def test_pilot_cannot_rescue_contamination_only_or_break_temporal_continuity(self):
        contaminated = [d for d in r._days(date(2024, 1, 1), END) if d.day == 1]
        bad = search(self.rows.values(), contaminated)
        self.assertEqual(bad["status"], "BLOCKED")
        self.assertTrue(bad["tier_stops"]["pilot"].startswith("withheld"))
        start = END - 479 * DAY
        rows = [v for d, v in self.rows.items() if d not in (END - 30 * DAY, END - 60 * DAY)]
        short = search(rows, start=start)
        self.assertEqual(short["status"], "BLOCKED")
        self.assertTrue(
            any(
                "insufficient_contiguous_test_days" in i["reasons"]
                for i in short["attempts"]
                if i["tier"] == "pilot"
            )
        )

    def test_mask_stage_specific_timestamp_and_no_d7_vintage(self):
        d = date(2025, 3, 30)
        normal = synthetic(d)
        self.assertEqual(len(normal.eligible_utc), 46)
        old = d + 12 * DAY
        late = datetime.combine(old, datetime.min.time(), UTC)
        row = r.SnapshotDay(d, normal.eligible_utc, (None,) + normal.wind_version_utc[1:], (late,) * 46)
        versions = {d: row.known_version_times()}
        self.assertEqual(len(versions[d]), 45)
        early, _, _ = r._counts(d, d, late - timedelta(seconds=1), versions)
        self.assertEqual(early["matched_slots"], 0)
        after, _, _ = r._counts(d, d, late, versions)
        self.assertEqual(after["matched_slots"], 45)
        self.assertEqual(after["complete_days"], 0)
        with self.assertRaises(ValueError):
            r.SnapshotDay.from_record(row.record() | {"wind_mw": 15})
        with self.assertRaises(ValueError):
            r.SnapshotDay(d, (normal.eligible_utc[0],) * 2, (), ())
        with self.assertRaises(ValueError):
            r.SnapshotDay(d, normal.eligible_utc, (), ())

    def test_empty_audit_keeps_every_attempts_actual_denominators(self):
        out = search([])
        self.assertEqual(out["status"], "BLOCKED")
        self.assertEqual(set(a["tier"] for a in out["attempts"]), {"regular", "pilot"})
        for a in out["attempts"]:
            for block in r.BLOCKS:
                self.assertEqual(a["blocks"][block]["matched_slots"], 0)
                self.assertEqual(a["blocks"][block]["complete_days"], 0)
            self.assertGreater(a["blocks"]["test"]["expected_slots"], 0)
        for season, dims in out["attempts"][0]["blocks"]["test"]["season_calendar_complete"].items():
            self.assertGreater(dims[0], 0)
        self.assertIn("2025-01-15", out["exposed_days"])


class RecoveryPermitTests(unittest.TestCase):
    def fixture(self, root):
        def store(name, obj):
            path = root / name
            path.write_bytes(r.canonical_bytes(obj))
            return path

        files = {}

        def object_ref(name, obj):
            path = store(name, obj)
            digest = r.sha256(path.read_bytes())
            files[digest] = path
            return digest

        obj = object_ref("fixture-raw", {"synthetic_test_only": True})
        probes = {}
        for s in ["WINDFOR", "FUELHH", "DISEBSP"]:
            receipt = {
                "request": {"source": s},
                "capture": "http_body",
                "retrieved_utc": r._stamp(SNAP),
                "body_bytes": files[obj].stat().st_size,
                "sha256": obj,
            }
            probes[s] = [object_ref(s, receipt)]
        start = END - 479 * DAY
        days = [synthetic(d) for d in r._days(start, END)]
        out = search(days, start=start)
        parents = {"brief": BRIEF, "objects": files, "projections": {}}
        parents["dependency_lock"] = files[obj]
        proof = {"status": "PASS", "evidence_refs": [obj]}
        digestmap = {}
        for k in r.SAFE_MODELSIDE:
            path = store(k, [{"date": d, "split": k} for d in out["eligible_days"][k]])
            parents["projections"][k] = path
            digestmap[k] = r.sha256(path.read_bytes())
        values = {
            "raw_manifest": {
                "evidence_class": "real_provider_snapshot",
                "receipt_sha256": probes,
                "snapshot_utc": r._stamp(SNAP),
                "coverage_start": str(start),
            },
            "audit_calendar": {
                "coverage_start": str(start),
                "snapshot_utc": r._stamp(SNAP),
                "days": [v.record() for v in days],
                "search": out,
            },
            "exposures": {
                "registered_utc": r._stamp(SNAP - DAY),
                "outcome_exposed_dates": out["exposed_days"],
            },
            "rights": proof | {"private_research_allowed": True, "sources": list(probes)},
            "features": proof
            | {
                "feature_families": ["WINDFOR", "calendar", "horizon"],
                "hour_interval_semantics_verified": True,
                "no_target_lags": True,
            },
            "test_access": proof
            | {
                "test_range": out["boundaries"]["test"],
                "test_target_joins": 0,
                "modeller_can_read_test_targets": False,
            },
            "implementation": {"code_commit": "0" * 40, "dependency_lock_sha256": obj},
            "model_inputs": {
                "projection_sha256": digestmap,
                "ordered_utc_key_sha256": out["ordered_utc_key_sha256"],
            },
        }
        parents.update({k: store(k, v) for k, v in values.items()})
        protocol = BRIEF.parents[1] / "phase-2r/protocol.json"
        return {
            "search": out,
            "protocol_path": protocol,
            "parents": parents,
            "metadata": {
                "run_id": "fixture",
                "implementer": "fixture-engineer",
                "python": "fixture",
                "tzdb": "fixture",
                "protocol_sha256": r.sha256(protocol.read_bytes()),
            },
        }

    def test_true_separate_signature_and_offline_model_digest_then_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.fixture(root)
            draft = r.recovery_freeze(**inputs)
            self.assertEqual(draft["state"], "INCOMPLETE_NO_FIT")
            self.assertIsNotNone(draft["candidate_sha256"], draft["issues"])
            key = root / "fixture_ephemeral_key"
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)],
                capture_output=True,
                check=True,
            )
            signers = root / "allowed"
            signers.write_text("fixture-auditor " + key.with_suffix(".pub").read_text())
            rec = root / "receipt"
            rec.write_bytes(
                r.canonical_bytes(
                    {
                        "decision": "APPROVE_PHASE2R_BASELINE_FIT",
                        "candidate_sha256": draft["candidate_sha256"],
                        "reviewer": "fixture-auditor",
                        "approved_at_utc": r._stamp(SNAP),
                        "passed_checks": sorted(r.SIGNED_CHECKS),
                    }
                )
            )
            subprocess.run(
                ["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", "isobar.phase2r.fit", str(rec)],
                capture_output=True,
                check=True,
            )
            inputs.update(
                approval=rec,
                trusted_approval_sha256=r.sha256(rec.read_bytes()),
                signature=str(rec) + ".sig",
                trusted_signers=signers,
                trusted_signers_sha256=r.sha256(signers.read_bytes()),
                verification_utc=SNAP,
            )
            sealed = r.recovery_freeze(**inputs)
            self.assertEqual(sealed["state"], r.SEALED, sealed["issues"])
            anchor = r.verify_recovery_freeze(sealed, **inputs)
            with patch.object(Path, "open", side_effect=AssertionError("modeller touched storage")):
                self.assertEqual(r.require_recovery_permit(sealed, trusted_freeze_sha256=anchor), anchor)
                with self.assertRaises(ValueError):
                    r.require_recovery_permit(draft, trusted_freeze_sha256=anchor)
            forged = copy.deepcopy(sealed)
            forged["selected_tier"] = "regular_365"
            with self.assertRaises(ValueError):
                r.require_recovery_permit(forged, trusted_freeze_sha256=anchor)
            Path(inputs["signature"]).write_text("forged")
            self.assertIn("signature verification failed", " ".join(r.recovery_freeze(**inputs)["issues"]))
            inputs["parents"]["projections"]["validation"].write_bytes(b"[]")
            self.assertIn("Projection hash mismatch", " ".join(r.recovery_freeze(**inputs)["issues"]))

    def test_adversarial_protocol_rehash_cannot_approve_new_rules_or_leak_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.fixture(root)
            edited = root / "changed"
            edited.write_bytes(inputs["protocol_path"].read_bytes() + b"\n")
            inputs["protocol_path"] = edited
            inputs["metadata"]["protocol_sha256"] = r.sha256(edited.read_bytes())
            inputs["metadata"]["actual_test_prices"] = [1, 2, 3]
            result = r.recovery_freeze(**inputs)
            self.assertFalse(result["signed_review"])
            self.assertNotIn("actual_test_prices", result["metadata"])
            self.assertIn("Protocol digest differs", " ".join(result["issues"]))

    def test_unproved_hourly_extent_blocks_even_when_timestamp_grid_is_complete(self):
        with tempfile.TemporaryDirectory() as td:
            inputs = self.fixture(Path(td))
            f = inputs["parents"]["features"]
            obj = json.loads(f.read_bytes())
            obj["hour_interval_semantics_verified"] = False
            f.write_bytes(r.canonical_bytes(obj))
            out = r.recovery_freeze(**inputs)
            self.assertEqual(out["state"], "INCOMPLETE_NO_FIT")
            self.assertIsNone(out["candidate_sha256"])
            self.assertIn("hourly interval semantics", " ".join(out["issues"]))
            self.assertIsNone(out["signed_review"])
