"""Synthetic, independently computable v1.2 hour-start predictor tests."""

import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from isobar.calendar import cutoff
from isobar.diagnostics import score_day
from isobar.recovery_models import _couple
from isobar.references import calendar
from isobar.scenarios import Calibration
from isobar.signal_models import (
    HourStartFeatures,
    OffsetSnapshotDay,
    _run,
    fit_offset_models,
    run_signal_validation,
    score_offsets,
    summarise_offsets,
)

DAY = timedelta(days=1)
UTC = timezone.utc


def fixture_day(day, role):
    k = calendar(day)
    nk = np.floor(k / 3600) * 3600
    ofs = (k - nk) / 60
    age = (day - date(2024, 1, 1)).days
    hours = 19_000 + 2000 * np.sin(0.3 * np.arange(len(k) // 2) + age / 61)
    features = HourStartFeatures(
        day,
        k,
        nk[::2],
        hours,
        np.full(len(hours), cutoff(day).timestamp() - 1800),
        nk,
        ofs,
        tuple(str(int(t)) + "v1" for t in nk),
    )
    actual_g = (
        features.wind_mwh
        + np.where(ofs == 30, 4.0, -3.0)
        + 1.5 * np.sin(np.arange(len(k)) * 0.15 + age / 7)
    )
    price = -7 + 20 * np.cos(np.arange(len(k)) * 0.2 + age / 7)
    versions = np.stack((k + 1800, k + 2 * 86400), axis=1)
    return OffsetSnapshotDay(
        features, role, np.stack((actual_g, price), axis=1), versions
    )


def fixture(n_fit, n_cal, n_val):
    ds = {}
    start = date(2024, 1, 1)
    for role, n in (("fit", n_fit), ("calibration", n_cal), ("validation", n_val)):
        ds[role] = [fixture_day(start + i * DAY, role) for i in range(n)]
        start += DAY * (n + 8)
    return ds, {
        role: [str(days[0].day), str(days[-1].day)] for role, days in ds.items()
    }


def record(d):
    f = d.features

    def stamp(x):
        return datetime.fromtimestamp(x, UTC).isoformat()

    return {
        "date": str(d.day),
        "split": d.split,
        "delivery_utc": list(map(stamp, f.keys)),
        "native_start_utc": list(map(stamp, f.native_start)),
        "offset_minutes": f.offsets.tolist(),
        "signal_mw": np.repeat(f.hourly_forecast_mw, 2).tolist(),
        "publish_utc": list(map(stamp, np.repeat(f.hourly_publish, 2))),
        "signal_version": list(f.versions),
        "targets": d.targets.tolist(),
        "target_version_utc": [list(map(stamp, p)) for p in d.version_utc],
    }


class HourStartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds, cls.bounds = fixture(17, 109, 60)
        cls.val = cls.ds["validation"][0]
        cls.models = fit_offset_models(
            cls.ds["fit"], cls.ds["calibration"][0].features.origin
        )
        cls.model = cls.models["windfor_residual"]
        cls.cal = Calibration.fit(
            cls.model, cls.ds["calibration"], cls.val.features.origin
        )

    def test_native_floor_offset_on_both_clock_changes(self):
        for day, h in ((date(2024, 3, 31), 46), (date(2024, 10, 27), 50)):
            d = fixture_day(day, "validation")
            row = record(d)
            projected = OffsetSnapshotDay.from_mapping(row)
            np.testing.assert_array_equal(
                projected.features.offsets, np.tile([0, 30], h // 2)
            )
            np.testing.assert_array_equal(
                projected.features.native_start,
                projected.features.keys - projected.features.offsets * 60,
            )
            self.assertEqual(len(set(projected.features.native_start)), h // 2)
            self.assertEqual(len(set(projected.features.versions)), h // 2)
            # Neither observed later wind nor a provider-supported duration is a predictor.
            self.assertNotIn("supported_hours", row)
            with self.assertRaises(ValueError):
                OffsetSnapshotDay.from_mapping(dict(row, supported_hours=True))
            with self.assertRaises(ValueError):
                OffsetSnapshotDay.from_mapping(
                    dict(row, wind_actual_at_origin=row["targets"])
                )

    def test_invalid_hour_version_or_offset_rejects_entire_pair(self):
        row = record(self.val)
        for field, replacement in (
            ("native_start_utc", row["native_start_utc"][2]),
            ("signal_version", "a different version"),
            ("publish_utc", row["delivery_utc"][0]),
            ("offset_minutes", 0),
            ("signal_mw", row["signal_mw"][1] + 2),
        ):
            with self.subTest(field=field):
                changed = list(row[field])
                changed[1] = replacement
                with self.assertRaises(ValueError):
                    OffsetSnapshotDay.from_mapping(dict(row, **{field: changed}))
        with self.assertRaises(ValueError):
            OffsetSnapshotDay.from_mapping(
                dict(row, native_start_utc=row["native_start_utc"][:-1])
            )
        with self.assertRaises(ValueError):
            OffsetSnapshotDay.from_mapping(dict(row, split="test"))
        with self.assertRaises(ValueError):
            OffsetSnapshotDay.from_mapping(
                dict(row, offset_minutes=[float("nan")] * len(row["offset_minutes"]))
            )

    def test_same_offset_fallback_and_training_residual_oracle(self):
        f = self.val.features
        m = self.model.predict(f)
        for j, minute in ((0, 0), (1, 30)):
            raw = sorted(
                float(a) - float(d.features.hourly_forecast_mw[i // 2]) / 400
                for d in self.ds["fit"]
                for i, a in enumerate(d.targets[:, 0])
                if i % 2 == j
            )
            centre = float(f.hourly_forecast_mw[0]) / 400
            self.assertEqual(m.pool_levels[j][0], f"offset_{minute}")
            self.assertAlmostEqual(
                m.slots[j][0].quantile(0.5), max(0, centre + raw[(len(raw) - 1) // 2])
            )
            # Price and the seasonal model legitimately retain the original all-cell fallback.
            self.assertEqual(m.pool_levels[j][1], "all")
            self.assertEqual(
                self.models["seasonal"].predict(f).pool_levels[j], ("all", "all")
            )
        self.assertLess(m.slots[0][0].quantile(0.99), m.slots[1][0].quantile(0.01))

    def test_per_offset_metrics_signed_bias_and_paired_day_counts(self):
        d = self.val
        m = self.model.predict(d.features)
        paths = _couple(m, self.cal, self.cal.windows(len(m.keys)), d.features.origin)
        metrics, arrays = score_day(m, self.cal, paths, d, 20.0, (30, 15))
        grouped = score_offsets(d, paths, arrays)
        for start, name in ((0, "offset_0"), (1, "offset_30")):
            expected = sum(
                d.features.hourly_forecast_mw[i // 2] / 400.0 - d.targets[i, 0]
                for i in range(start, len(m.keys), 2)
            ) / (len(m.keys) // 2)
            self.assertAlmostEqual(grouped[name]["raw_signal_bias_mwh"], expected)
            signed_mean = sum(
                paths.values[:, i, 0].mean() - d.targets[i, 0]
                for i in range(start, len(m.keys), 2)
            ) / (len(m.keys) // 2)
            self.assertAlmostEqual(
                grouped[name]["G"]["distribution_mean_bias"], signed_mean
            )
            independent = []
            for i in range(start, len(m.keys), 2):
                y = d.targets[i, 1]
                for j, q in enumerate((0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)):
                    e = y - arrays["quantiles"][i, 1, j]
                    independent.append(q * e if e >= 0 else (q - 1) * e)
            self.assertAlmostEqual(
                grouped[name]["P"]["pinball"], sum(independent) / len(independent)
            )
            self.assertEqual(
                sum(grouped[name]["P"]["calibrated_pit_bins"]), len(m.keys) // 2
            )
        self.assertAlmostEqual(grouped["combined"]["G"]["crps"], metrics["G"]["crps"])
        self.assertAlmostEqual(
            grouped["combined"]["G"]["coverage_0.90"],
            np.mean(
                [grouped[s]["G"]["coverage_0.90"] for s in ("offset_0", "offset_30")]
            ),
        )
        summary = summarise_offsets(
            {str(d.day): grouped}, [d.day + i * DAY for i in range(60)]
        )
        self.assertEqual(summary["offset_30_minus_0"]["days"], 1)
        contrast = summary["offset_30_minus_0"]["raw_signal_bias_mwh"]
        self.assertAlmostEqual(
            contrast["estimate"],
            grouped["offset_30"]["raw_signal_bias_mwh"]
            - grouped["offset_0"]["raw_signal_bias_mwh"],
        )

    def test_immutable_offset_evidence_and_live_gate(self):
        ds = {**self.ds, "validation": self.ds["validation"][::15]}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "fixture"
            receipt = _run(
                ds,
                self.bounds,
                self.ds["validation"][-1].mature,
                output_dir=dest,
                scope="synthetic_fixture",
                parent_digest="synthetic",
            )
            self.assertEqual(
                receipt["schema"], "isobar.hour-start-reference-validation/1.2"
            )
            self.assertEqual(
                receipt["files_sha256"]["validation.json"],
                hashlib.sha256((dest / "validation.json").read_bytes()).hexdigest(),
            )
            with np.load(
                dest / "windfor_residual" / f"{self.val.day}.npz", allow_pickle=False
            ) as data:
                self.assertEqual(data["paths"].shape, (1000, 48, 2))
                np.testing.assert_array_equal(
                    data["offset_minutes"], self.val.features.offsets
                )
                np.testing.assert_array_equal(
                    data["signal_versions"], self.val.features.versions
                )
        with self.assertRaises(ValueError):
            run_signal_validation(
                projection_paths=None,
                permit={},
                trusted_permit_sha256="a" * 64,
                output_dir=None,
            )


if __name__ == "__main__":
    if sys.argv[1:] == ["--pilot-fixture"]:
        ds, bounds = fixture(180, 120, 60)
        with tempfile.TemporaryDirectory() as tmp:
            r = _run(
                ds,
                bounds,
                ds["validation"][-1].mature,
                output_dir=Path(tmp) / "pilot",
                scope="synthetic_fixture",
                parent_digest="v1.2-numerical-fixture",
            )
            print(
                json.dumps(
                    {
                        k: r[k]
                        for k in (
                            "scope",
                            "validation_periods",
                            "validation_calendar_days",
                            "fit_seconds",
                            "wall_seconds",
                            "peak_rss_gib",
                        )
                    }
                )
            )
            print(
                "per-offset periods:",
                r["validation_periods"] // 2,
                "private artifact hashes:",
                len(r["files_sha256"]),
                "validation sha256:",
                r["files_sha256"]["validation.json"],
            )
    else:
        unittest.main()
