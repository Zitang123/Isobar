"""Synthetic metadata and temporary mocked reviewer receipts only. No market targets are used."""

import copy
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from isobar import freeze as f


TEMPLATE = Path(__file__).resolve().parents[1] / "docs/blueprint/protocol-template.json"
DAY = timedelta(days=1)
SNAP = datetime(2026, 12, 1, 17, tzinfo=timezone.utc)
START = date(2024, 1, 1)
END = date(2026, 11, 24)


def artificial_day(d):
    return f.DayMask(d, f._slots(d), f._deadline(d) - DAY, f._deadline(d))


def choose(rows, exposed=(), **kwargs):
    return f.search_windows(rows.values(), snapshot_utc=SNAP, exposed_days=exposed, **kwargs)


class SplitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {d: artificial_day(d) for d in f._days(START, END)}
        cls.chosen = choose(cls.rows)

    def test_clocks_and_dst_are_physical_and_snap_to_local_noon(self):
        self.assertEqual(
            [len(f._slots(date(2025, m, d))) for m, d in [(3, 30), (1, 15), (10, 26)]], [46, 48, 50]
        )
        self.assertEqual(
            f._mature_end(datetime.fromisoformat("2025-07-08T10:59:59+00:00")), date(2025, 6, 30)
        )
        self.assertEqual(
            f._mature_end(datetime.fromisoformat("2025-07-08T11:00:00+00:00")), date(2025, 7, 1)
        )
        self.assertEqual(f._mature_end(datetime.fromisoformat("2027-01-10T11:00:00+00:00")), f.LAST_DAY)
        with self.assertRaises(ValueError):
            f.search_windows([], snapshot_utc=datetime(2026, 11, 1), exposed_days=[])

    def test_preferred_window_and_guard_arithmetic(self):
        w = self.chosen
        self.assertEqual(w["status"], "PASS")
        self.assertEqual(w["boundaries"]["fit"][0], START.isoformat())
        self.assertEqual(w["boundaries"]["test"], ["2025-11-25", "2026-11-24"])
        previous = None
        for key, (lo, hi) in w["boundaries"].items():
            lo, hi = date.fromisoformat(lo), date.fromisoformat(hi)
            if previous:
                self.assertEqual(lo, previous + DAY)
            if key.startswith("guard"):
                self.assertEqual(hi - lo, 7 * DAY)
            previous = hi
        stats = w["attempts"][0]["blocks"]
        self.assertEqual(
            [stats[b]["calendar_days"] for b in ("calibration", "validation", "test")], [180, 90, 365]
        )
        self.assertEqual(w["inference_capacity"]["tail_day_equivalents"], 18.25)
        self.assertTrue(w["inference_capacity"]["directional_sample_minima_met"])
        self.assertIn("2025-01-15", w["exposed_days"])

    def test_exposure_invalidates_entire_calendar_even_on_missing_day(self):
        rows = dict(self.rows)
        exposed = date(2025, 12, 4)
        del rows[exposed]
        search = choose(rows, [exposed])
        first, fallback = search["attempts"]
        self.assertEqual(first["test_calendar_days"], 365)
        self.assertIn("test_includes_preexposed_dates", first["reasons"])
        self.assertEqual(fallback["test_calendar_days"], 240)
        self.assertTrue(search["inference_capacity"]["fallback_descriptive_only"])
        self.assertFalse(search["inference_capacity"]["directional_sample_minima_met"])

    def test_recent_gap_forces_month_end_search_and_preserves_recent_failures(self):
        rows = {d: r for d, r in self.rows.items() if d <= END - 4 * DAY}
        out = choose(rows)
        self.assertEqual(
            [(i["anchor"], i["test_calendar_days"]) for i in out["attempts"]][:3],
            [(END.isoformat(), 365), (END.isoformat(), 240), ("2026-10-31", 365)],
        )
        self.assertIn("test_gap_longer_than_3_days", out["attempts"][0]["reasons"])
        self.assertEqual(out["boundaries"]["test"][1], "2026-10-31")

    def test_longest_run_and_season_coverage(self):
        rows = dict(self.rows)
        start = date.fromisoformat(self.chosen["boundaries"]["test"][0])
        for n in (100, 200, 300):
            del rows[start + n * DAY]
        out = choose(rows)
        first = out["attempts"][0]
        self.assertEqual(first["blocks"]["test"]["max_gap"], 1)
        self.assertIn("test_complete_run_shorter_than_180_days", first["reasons"])
        rows = dict(self.rows)
        for n in range(10):
            del rows[date(2026, 6, 1) + 2 * n * DAY]
        self.assertIn("test:2026-JJA:complete_days_below_90pct", choose(rows)["attempts"][0]["reasons"])

    def test_slot_and_day_denominators_and_stage_maturity(self):
        lo = date(2025, 10, 25)
        hi = lo + DAY
        rows = {d: artificial_day(d) for d in [lo, hi]}
        row = rows[hi]
        rows[hi] = f.DayMask(
            hi, row.eligible_utc[:-1], row.latest_label_release, row.vintage_proven_through
        )
        stats, eligible, failed = f._block(rows, (lo, hi), SNAP, SNAP)
        self.assertEqual(
            (stats["expected_slots"], stats["matched_slots"], eligible), (98, 97, [lo.isoformat()])
        )
        self.assertIn("complete_days_below_95pct", failed)
        self.assertNotIn("matched_half_hours_below_95pct", failed)
        row = artificial_day(lo)
        self.assertEqual(
            f._accepted_slots(row, SNAP, f._deadline(lo) - timedelta(seconds=1))[1],
            "immature_at_stage_clock",
        )
        self.assertEqual(f._accepted_slots(row, SNAP, f._deadline(lo)), (48, None))
        early = f.DayMask(lo, row.eligible_utc, row.latest_label_release, row.vintage_proven_through - DAY)
        late = f.DayMask(lo, row.eligible_utc, f._deadline(lo) + DAY, SNAP)
        missing = f.DayMask(lo, row.eligible_utc, None, None)
        self.assertEqual([f._accepted_slots(r, SNAP, SNAP)[0] for r in [early, late, missing]], [0, 0, 0])

    def test_fraction_equality_and_short_season(self):
        start = date(2025, 2, 28)
        end = start + 19 * DAY
        rows = {d: artificial_day(d) for d in f._days(start + DAY, end)}
        stats, _, failures = f._block(rows, (start, end), SNAP, SNAP)
        self.assertEqual((stats["complete_days"], stats["calendar_days"]), (19, 20))
        self.assertEqual(stats["seasons_calendar_complete"]["2025-DJF"], [1, 0])
        self.assertEqual(failures, [])  # Exactly 95% overall. The one-day winter fragment has no 90% gate.
        del rows[end]
        _, _, failures = f._block(rows, (start, end), SNAP, SNAP)
        self.assertIn("matched_half_hours_below_95pct", failures)
        self.assertIn("complete_days_below_95pct", failures)

    def test_mask_rejects_values_duplicates_wrong_key_and_short_coverage(self):
        d = date(2025, 3, 30)
        row = artificial_day(d)
        contaminated = row.record() | {"actual_price": 17}
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            f.DayMask.from_record(contaminated)
        for keys in ((row.eligible_utc[0],) * 2, (row.eligible_utc[0] + timedelta(minutes=1),)):
            with self.assertRaises(ValueError):
                f.DayMask(d, keys, None, None)
        with self.assertRaises(ValueError):
            f.search_windows([row, row], snapshot_utc=SNAP, exposed_days=[])
        out = choose(self.rows, coverage_start=date(2025, 3, 1))
        self.assertEqual(out["status"], "BLOCKED")
        self.assertTrue(all("fit_shorter_than_365_days" in i["reasons"] for i in out["attempts"]))


class FreezeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {d: artificial_day(d) for d in f._days(START, END)}
        cls.search = choose(cls.rows)

    def setup_inputs(self, root):
        # Private temp files play the roles of the source, immutable parents and independent reviewer.
        def dump(name, payload):
            path = root / name
            path.write_bytes(f.canonical_bytes(payload))
            return path

        search = self.search
        audit = {
            "days": [d.record() for d in self.rows.values()],
            "snapshot_utc": search["snapshot_utc"],
            "coverage_start": search["coverage_start"],
            "exposed_days": search["exposed_days"],
            "search": search,
        }
        obj = dump("fixture-object", {"fixture": True})
        digest = f.sha256(obj.read_bytes())
        ref = {"raw_sha256s": [digest], "vintage_proof_sha256s": [digest]}
        provenance = {
            "snapshot_utc": search["snapshot_utc"],
            "evidence_class": "qualified_real_archive",
            "coverage_start": search["coverage_start"],
            "sources": {k: ref for k in ["forecast", "outturn", "price"]},
        }
        support = {"status": "PASS", "evidence_refs": [digest]}
        values = {
            "coverage_audit_and_window_attempts": audit,
            "ordered_eligible_days_keys": {
                "days": search["eligible_days"],
                "ordered_utc_key_sha256": search["ordered_utc_key_sha256"],
            },
            "split_boundaries": search["boundaries"],
            "raw_and_vintage_manifest": provenance,
            "all_known_exposed_dates_and_reviewer_attestation": {
                "attested_by": "fixture-reviewer",
                "exposed_days": search["exposed_days"],
            },
            "sealed_target_policy_and_access_ledger": {
                "test_target_joins": 0,
                "modeller_can_read_test_targets": False,
                "status": "SEALED",
                "test_range": search["boundaries"]["test"],
            },
            "source_licence_and_attribution_register": support,
            "qualified_population_crosswalk": support,
            "feature_availability_proof_manifest": support,
            "transform_feature_and_model_manifests": {
                "fit_scope": "fit_only",
                "fit_range": search["boundaries"]["fit"],
                "evidence_refs": [digest],
            },
            "code_commit_and_dependency_lock": {"code_commit": "a" * 40, "dependency_lock_sha256": digest},
        }
        parents = {k + "_sha256": dump(k, val) for k, val in values.items()}
        parents.update(
            protocol_spec_sha256=TEMPLATE.parent / "RESEARCH-PROTOCOL.md",
            dependency_lock=obj,
            objects={digest: obj},
        )
        meta = {
            "run_id": "unit-test",
            "implementer": "fixture-implementer",
            "timezone_database_and_runtime_versions": {
                "tzdb": "fixture-version",
                "python": "fixture-version",
            },
            "optional_augmentation_enabled_and_reason": {"enabled": False, "reason": "Phase 2"},
            "optional_comparator_identity_or_explicit_none": "none",
        }
        return {"search": search, "metadata": meta, "parents": parents}

    def test_independent_pin_and_replay_and_reject_tampering(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.setup_inputs(root)
            draft = f.phase2_freeze(TEMPLATE, **inputs)
            self.assertEqual(draft["state"], "INCOMPLETE_NO_FIT")
            candidate = draft["freeze_review"]["candidate_sha256"]
            self.assertIsNotNone(candidate, draft["freeze_review"])
            receipt = {
                "candidate_sha256": candidate,
                "decision": "APPROVE_REAL_BASELINE_FIT",
                "reviewer": "fixture-independent",
                "approved_at_utc": "2026-12-01T18:00:00Z",
                "passed_checks": sorted(f.REVIEW_CHECKS),
            }
            receipt_path = root / "receipt"
            receipt_path.write_bytes(f.canonical_bytes(receipt))
            inputs.update(
                approval=receipt_path, trusted_approval_sha256="a" * 64, verification_utc=SNAP + DAY
            )
            self.assertEqual(f.phase2_freeze(TEMPLATE, **inputs)["state"], "INCOMPLETE_NO_FIT")
            inputs["trusted_approval_sha256"] = f.sha256(receipt_path.read_bytes())
            future_review = dict(inputs, verification_utc=SNAP)
            self.assertIn(
                "exceeds audit clock",
                " ".join(f.phase2_freeze(TEMPLATE, **future_review)["freeze_review"]["issues"]),
            )
            sealed = f.phase2_freeze(TEMPLATE, **inputs)
            self.assertEqual(sealed["state"], "SEALED_FOR_PHASE2_BASELINE_FIT", sealed["freeze_review"])
            audited_digest = f.verify_freeze(sealed, TEMPLATE, **inputs)
            self.assertEqual(audited_digest, f.sha256(f.canonical_bytes(sealed)))
            self.assertEqual(
                f.require_fit_permit(sealed, trusted_freeze_sha256=audited_digest), audited_digest
            )
            with self.assertRaises(ValueError):
                f.require_fit_permit(sealed, trusted_freeze_sha256=None)
            with self.assertRaises(ValueError):
                f.require_fit_permit(draft, trusted_freeze_sha256=audited_digest)
            # Free-form state changes or swapped parent bytes cannot carry the receipt to another run.
            forged = copy.deepcopy(sealed)
            forged["freeze_before_fit"]["run_id"] = "another-run"
            with self.assertRaises(ValueError):
                f.verify_freeze(forged, TEMPLATE, **inputs)
            inputs["parents"]["dependency_lock"].write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                f.verify_freeze(sealed, TEMPLATE, **inputs)

    def test_missing_evidence_untrusted_data_and_mutated_rules(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.setup_inputs(root)
            self.assertFalse(
                any(
                    f.phase2_freeze(TEMPLATE, search={}, metadata={}, parents={})[
                        "freeze_before_fit"
                    ].values()
                )
            )
            parent = inputs["parents"]["raw_and_vintage_manifest_sha256"]
            obj = json.loads(parent.read_bytes())
            obj["evidence_class"] = "synthetic_fixture"
            parent.write_bytes(f.canonical_bytes(obj))
            self.assertIn(
                "qualified real archive",
                " ".join(f.phase2_freeze(TEMPLATE, **inputs)["freeze_review"]["issues"]),
            )
            bad = root / "template"
            bad.write_bytes(TEMPLATE.read_bytes() + b"\n")
            with self.assertRaises(ValueError):
                f.phase2_freeze(bad, **inputs)

    def test_opened_holdout_or_relabelled_eligible_day_cannot_freeze(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.setup_inputs(root)
            ledger = inputs["parents"]["sealed_target_policy_and_access_ledger_sha256"]
            d = json.loads(ledger.read_text())
            d["test_target_joins"] = 1
            ledger.write_bytes(f.canonical_bytes(d))
            self.assertIn(
                "Test-target access ledger failed",
                " ".join(f.phase2_freeze(TEMPLATE, **inputs)["freeze_review"]["issues"]),
            )
            proposed = copy.deepcopy(self.search)
            proposed["eligible_days"]["test"].pop()
            inputs["search"] = proposed
            self.assertIn(
                "does not replay", " ".join(f.phase2_freeze(TEMPLATE, **inputs)["freeze_review"]["issues"])
            )
