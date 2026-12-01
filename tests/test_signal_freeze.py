"""Private ephemeral source fixtures only. No archived target is opened, no real signature is issued."""

from __future__ import annotations
import json
import subprocess
import tempfile
import unittest
from datetime import date, datetime, UTC, timedelta
from pathlib import Path
from unittest.mock import patch

from isobar import signal_freeze as sf
from isobar.acquire import encode
from isobar.calendar import cutoff, slots, STEP
from isobar.freeze import canonical_bytes, sha256
from isobar.recovery_acquire import req
from isobar.recovery_data import Reading
from isobar.recovery_freeze import SnapshotDay, search_recovery_windows, require_recovery_permit

ROOT = Path(__file__).resolve().parents[1]
PROTO = ROOT / "docs/phase-2s/protocol.json"
BRIEF = ROOT / "docs/briefs/PHASE-2S-ENGINEER.md"
DAY = timedelta(days=1)
SNAP = datetime(2026, 11, 20, 14, tzinfo=UTC)
END = date(2026, 11, 13)
START = END - 479 * DAY


def synthetic_archive(root):
    # This helper simulates the provider adapters' receipt envelopes in an explicitly synthetic test.
    # Short-lived test reviewer credentials never enter the repository or a real permission chain.
    objects = {}
    hashes = {s: [] for s in ("WINDFOR", "FUELHH", "DISEBSP")}
    masks = []
    lineage = {}
    day_rows = {}

    def write(obj, name=None):
        body = encode(obj)
        digest = sha256(body)
        path = root / (name or digest)
        path.write_bytes(body)
        objects[digest] = path
        return digest

    for i in range((END - START).days + 1):
        d = START + i * DAY
        keys = slots(d)
        hours = keys[::2]
        origin = cutoff(d)
        version = origin - timedelta(minutes=30)
        fields = {
            "WINDFOR": [
                {
                    "dataset": "WINDFOR",
                    "startTime": sf._stamp(k),
                    "publishTime": sf._stamp(version),
                    "generation": 8100 + j,
                }
                for j, k in enumerate(hours)
            ],
            "FUELHH": [
                {
                    "dataset": "FUELHH",
                    "startTime": sf._stamp(k),
                    "publishTime": sf._stamp(k + STEP),
                    "generation": 21000 + j,
                    "settlementDate": str(d),
                    "settlementPeriod": j + 1,
                    "fuelType": "WIND",
                }
                for j, k in enumerate(keys)
            ],
            "DISEBSP": [
                {
                    "startTime": sf._stamp(k),
                    "createdDateTime": sf._stamp(k + DAY),
                    "systemSellPrice": -10 + j,
                    "systemBuyPrice": -10 + j,
                    "settlementDate": str(d),
                    "settlementPeriod": j + 1,
                }
                for j, k in enumerate(keys)
            ],
        }
        bodies = {}
        for source, rows in fields.items():
            body = {"data": rows}
            if source == "DISEBSP":
                body["metadata"] = {"datasets": ["DISEBSP"]}
            digest = write(body)
            bodies[source] = digest
            receipt = {
                "capture": "http_body",
                "request": req(source, d, d),
                "body_bytes": objects[digest].stat().st_size,
                "rows": len(rows),
                "sha256": digest,
                "retrieved_utc": sf._stamp(SNAP),
            }
            hashes[source].append(write(receipt))
        record = {
            "date": str(d),
            "split": None,
            "delivery_utc": [],
            "native_start_utc": [],
            "offset_minutes": [],
            "signal_mw": [],
            "publish_utc": [],
            "signal_version": [],
            "targets": [],
            "target_version_utc": [],
        }
        lines = []
        for j, k in enumerate(keys):
            h = j // 2
            native = fields["WINDFOR"][h]
            fp = sha256(encode(native))
            offset = 30 * (j % 2)
            t, n, p = sf._stamp(k), native["startTime"], native["publishTime"]
            for name, v in zip(
                (
                    "delivery_utc",
                    "native_start_utc",
                    "offset_minutes",
                    "publish_utc",
                    "signal_version",
                    "signal_mw",
                ),
                (t, n, offset, p, fp, native["generation"]),
            ):
                record[name].append(v)
            record["targets"].append([(21000 + j) / 400, -10 + j])
            record["target_version_utc"].append([sf._stamp(k + STEP), sf._stamp(k + DAY)])
            lines.append([t, n, offset, p, fp, bodies["WINDFOR"], h])
        lineage[str(d)] = lines
        day_rows[str(d)] = record
        masks.append(SnapshotDay(d, keys, tuple(k + STEP for k in keys), tuple(k + DAY for k in keys)))
    search = sf.search_signal_windows(masks, snapshot_utc=SNAP, exposed_days=[], coverage_start=START)
    if search["selected_tier"] != "pilot_90":
        raise AssertionError(search["selected_tier"])
    proj = {}
    pdig = {}
    for split in ("fit", "calibration", "validation"):
        subset = [day_rows[d] | {"split": split} for d in search["eligible_days"][split]]
        dig = write(subset, split)
        proj[split] = objects[dig]
        pdig[split] = dig
    witness = write({"fixture_only": True})
    proof = {"status": "PASS", "evidence_refs": [witness]}
    fname = {"brief": BRIEF, "dependency_lock": objects[witness], "objects": objects, "projections": proj}
    values = {
        "raw_manifest": {
            "evidence_class": "real_provider_snapshot",
            "receipt_sha256": hashes,
            "snapshot_utc": sf._stamp(SNAP),
            "coverage_start": str(START),
        },
        "audit_calendar": {
            "coverage_start": str(START),
            "snapshot_utc": sf._stamp(SNAP),
            "days": [m.record() for m in masks],
            "search": search,
        },
        "exposures": {
            "registered_utc": sf._stamp(SNAP - DAY),
            "outcome_exposed_dates": search["exposed_days"],
        },
        "rights": proof | {"private_research_allowed": True, "sources": list(hashes)},
        "features": proof
        | {
            "feature_families": ["WINDFOR", "calendar", "horizon", "offset_minutes"],
            "mapping": "floor_hour_utc",
            "provider_interval_claim": False,
            "no_target_lags": True,
            "offset_lineage_sha256": write(lineage),
        },
        "transport": proof
        | {
            "archive_complete": True,
            "elapsed_seconds": 12,
            "remaining_required_requests": 0,
            "pilot_verified": True,
        },
        "test_access": proof
        | {
            "test_target_joins": 0,
            "modeller_can_read_test_targets": False,
            "test_range": search["boundaries"]["test"],
        },
        "implementation": {"code_commit": "a" * 40, "dependency_lock_sha256": witness},
        "model_inputs": {
            "projection_sha256": pdig,
            "ordered_utc_key_sha256": search["ordered_utc_key_sha256"],
        },
    }
    for n, v in values.items():
        fname[n] = objects[write(v, n)]
    return {
        "search": search,
        "protocol_path": PROTO,
        "parents": fname,
        "metadata": {
            "run_id": "synthetic",
            "implementer": "fixture-implementer",
            "python": "fixture",
            "tzdb": "fixture",
            "protocol_sha256": sf.PROTOCOL_SHA,
        },
    }, lineage


class SignalFreezeTests(unittest.TestCase):
    def test_search_matches_unchanged_chronology_without_modifying_v11(self):
        old = search_recovery_windows([], snapshot_utc=SNAP, exposed_days=[])
        new = sf.search_signal_windows([], snapshot_utc=SNAP, exposed_days=[])
        self.assertEqual(new | {"schema": old["schema"]}, old)
        self.assertNotEqual(new["schema"], old["schema"])
        empty = sf.signal_freeze(
            search=new,
            protocol_path=PROTO,
            parents={"brief": BRIEF},
            metadata={"protocol_sha256": sf.PROTOCOL_SHA},
        )
        self.assertEqual(empty["state"], "INCOMPLETE_NO_FIT")
        self.assertIsNone(empty["signed_review"])
        self.assertEqual(empty["protocol_sha256"], sf.PROTOCOL_SHA)
        with self.assertRaises(ValueError):
            sf.require_signal_permit(empty, trusted_freeze_sha256=sha256(canonical_bytes(empty)))

    def test_each_offset_and_repeated_clock_hour_resolve_to_exact_known_key(self):
        for d, n in [(date(2024, 3, 31), 46), (date(2024, 10, 27), 50)]:
            keys = slots(d)
            self.assertEqual(len(keys), n)
            records = {}
            proof = []
            for j, k in enumerate(keys):
                native = k.replace(minute=0)
                o = (k - native).seconds // 60
                at = cutoff(d) - STEP
                row = Reading(native, at, 18000 + j // 2, "a" * 64, j // 2, sha256(str(j // 2).encode()))
                records[native] = row
                proof.append(
                    [
                        sf._stamp(k),
                        sf._stamp(native),
                        o,
                        sf._stamp(at),
                        row.row_sha256,
                        row.body_sha256,
                        row.index,
                    ]
                )
            result = sf._signals(d, keys, proof, records)
            self.assertEqual([x[2] for x in result], [0, 30] * (n // 2))
            wrong = [list(x) for x in proof]
            wrong[1][2] = 0
            with self.assertRaises(ValueError):
                sf._signals(d, keys, wrong, records)
            with self.assertRaises(ValueError):
                sf._signals(d, keys, proof, {k: v for k, v in records.items() if k != keys[0]})
            records[keys[0]] = Reading(
                keys[0], cutoff(d) + STEP, 18000, "a" * 64, 0, records[keys[0]].row_sha256
            )
            with self.assertRaises(ValueError):
                sf._signals(d, keys, proof, records)

    def test_private_archive_and_detached_signature_then_tamper(self):
        with tempfile.TemporaryDirectory() as tdir:
            root = Path(tdir)
            inputs, lineage = synthetic_archive(root)
            draft = sf.signal_freeze(**inputs)
            self.assertEqual(draft["state"], "INCOMPLETE_NO_FIT")
            self.assertTrue(draft["candidate_sha256"], draft["issues"])
            key = root / "fixture-signing-key"
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)],
                capture_output=True,
                check=True,
            )
            trust = root / "fixture-signers"
            trust.write_text("fixture-independent " + key.with_suffix(".pub").read_text())
            receipt = root / "fixture-approval"
            receipt.write_bytes(
                canonical_bytes(
                    {
                        "decision": "APPROVE_PHASE2S_BASELINE_FIT",
                        "candidate_sha256": draft["candidate_sha256"],
                        "reviewer": "fixture-independent",
                        "approved_at_utc": sf._stamp(SNAP),
                        "passed_checks": sorted(sf.SIGNED_CHECKS),
                    }
                )
            )
            subprocess.run(
                ["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", "isobar.phase2s.fit", str(receipt)],
                capture_output=True,
                check=True,
            )
            inputs.update(
                approval=receipt,
                trusted_approval_sha256=sha256(receipt.read_bytes()),
                signature=str(receipt) + ".sig",
                trusted_signers=trust,
                trusted_signers_sha256=sha256(trust.read_bytes()),
                verification_utc=SNAP,
            )
            sealed = sf.signal_freeze(**inputs)
            self.assertEqual(sealed["state"], sf.SEALED, sealed["issues"])
            anchor = sha256(canonical_bytes(sealed))
            with patch.object(Path, "open", side_effect=AssertionError("modeller accessed storage")):
                self.assertEqual(sf.require_signal_permit(sealed, trusted_freeze_sha256=anchor), anchor)
                with self.assertRaises(ValueError):
                    require_recovery_permit(sealed, trusted_freeze_sha256=anchor)
            first = next(iter(lineage))
            lineage[first][1][2] = 0
            b = encode(lineage)
            digest = sha256(b)
            obj = root / digest
            obj.write_bytes(b)
            inputs["parents"]["objects"][digest] = obj
            path = inputs["parents"]["features"]
            features = json.loads(path.read_bytes())
            features["offset_lineage_sha256"] = digest
            path.write_bytes(encode(features))
            rejected = sf.signal_freeze(**inputs)
            self.assertEqual(rejected["state"], "INCOMPLETE_NO_FIT")
            self.assertTrue(any("offset" in x for x in rejected["issues"]))
