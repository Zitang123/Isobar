"""Constructed local records. No network, provider outcome files or fit."""

from datetime import UTC, date, datetime, timedelta, timezone
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from isobar import signal_acquire as ingest
from isobar import signal_data as data
from isobar.acquire import sha
from isobar.calendar import slots, cutoff, STEP
from isobar.recovery_data import Reading, projected_day
from isobar.signal_models import OffsetSnapshotDay


def records(day):
    keys = slots(day)

    def reading(k, version, value, i):
        return Reading(k, version, value, "f" * 64, i, sha(f"fixture {k} {i}".encode()))

    return {
        "WINDFOR": {
            k: reading(k, cutoff(day), 24000, i) for i, k in enumerate(keys[::2])
        },
        "FUELHH": {k: reading(k, k + STEP, 24400, i) for i, k in enumerate(keys)},
        "DISEBSP": {k: reading(k, k + 2 * STEP, -1.5, i) for i, k in enumerate(keys)},
    }


class PointSignal(unittest.TestCase):
    def test_clock_change_native_row_identity_and_prior_semantics(self):
        for day, h in [
            (date(2024, 3, 31), 46),
            (date(2024, 10, 27), 50),
            (date(2025, 1, 15), 48),
        ]:
            native = records(day)
            rows = data.map_day(day, native)
            self.assertEqual(len(rows), h)
            trace = data.feature_lineage(rows)
            self.assertEqual([r[2] for r in trace], [0, 30] * (h // 2))
            for i in range(0, h, 2):
                self.assertEqual(trace[i][3:], trace[i + 1][3:])
                self.assertEqual(trace[i][1], trace[i + 1][1])
            self.assertEqual(len({r[1] for r in trace}), h // 2)
            self.assertFalse(projected_day(day, native, {}).eligible_utc)
            self.assertEqual(data.blind_day(day, rows).eligible_utc, slots(day))
            result = OffsetSnapshotDay.from_mapping(data.project(day, rows, "fit"))
            self.assertEqual(result.targets[0].tolist(), [61, -1.5])
            self.assertEqual(result.features.contract_basis_mwh[0], 50)
            self.assertNotIn("targets", data.blind_day(day, rows).record())
            with self.assertRaises(ValueError):
                data.project(day, rows, "test")

    def test_exact_native_only(self):
        day = date(2024, 10, 27)
        n = records(day)
        k = slots(day)[2]
        old = n["WINDFOR"].pop(k)
        self.assertFalse(any(r[0] in (k, k + STEP) for r in data.map_day(day, n)))
        n["WINDFOR"][k] = Reading(
            k, cutoff(day) + STEP, old.value, old.body_sha256, old.index, old.row_sha256
        )
        with self.assertRaisesRegex(ValueError, "cutoff"):
            data.map_day(day, n)
        with self.assertRaises(ValueError):
            data.coordinate(k + timedelta(seconds=1))
        with self.assertRaises(ValueError):
            data.coordinate(k.replace(tzinfo=None))
        self.assertEqual(
            data.coordinate((k + STEP).astimezone(timezone(timedelta(hours=1)))),
            (k, 30),
        )

    def test_native_pilot_is_subset_of_full_date_plan(self):
        measured = ingest.pilot_plan()
        full = ingest.plan(True)
        self.assertEqual(len(measured), 9)
        self.assertTrue(all(r in full for r in measured))
        self.assertEqual(sum(r["source"] == "DISEBSP" for r in measured), 7)
        self.assertGreater(ingest.forecast_budget(53.844323, 9, 1349), 5400)

    def test_transfer_cannot_be_timed_from_cache_or_another_route(self):
        start = datetime(2026, 12, 1, tzinfo=UTC)
        end = start + timedelta(seconds=30)
        receipts = [
            dict(
                request=r,
                capture="browser_download",
                retrieved_utc=(start + timedelta(seconds=2)).isoformat(),
            )
            for r in ingest.pilot_plan()
        ]
        ingest.validate_capture("browser", start, end, receipts)
        with self.assertRaises(ValueError):
            ingest.validate_capture("http", start, end, receipts)
        with self.assertRaises(ValueError):
            ingest.validate_capture(
                "browser", start + timedelta(seconds=3), end, receipts
            )
        with self.assertRaises(ValueError):
            ingest.validate_capture("browser", start, end, receipts[:-1])
        with self.assertRaises(ValueError):
            ingest.validate_capture(
                "browser", start, end + timedelta(hours=1), receipts
            )

    def test_no_bulk_get_before_measured_qualification(self):
        with TemporaryDirectory() as folder:
            with (
                patch("sys.argv", ["test", "bulk", "--store", folder, "--old", folder]),
                patch.object(ingest, "download") as get,
            ):
                with self.assertRaisesRegex(SystemExit, "BLOCKED"):
                    ingest.main()
                get.assert_not_called()
