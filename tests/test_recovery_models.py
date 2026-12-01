"""Synthetic fixtures for the v1.1 positive-unbounded G distribution and retrospective clocks."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from isobar.calendar import cutoff
from isobar.recovery_models import (
    SignalDay,
    SnapshotDay,
    _couple,
    _fit,
    _run,
    run_recovery_validation,
)
from isobar.references import calendar
from isobar.scenarios import Calibration
from isobar.diagnostics import score_day

DAY = timedelta(days=1)
UTC = timezone.utc


def fixture_start(day, split):
    keys = calendar(day)
    hourly = keys[::2]
    n = (day - date(2024, 1, 1)).days
    k = np.arange(len(hourly))
    f = 22500 + 1900 * np.cos(0.26 * k + n / 91)
    fday = SignalDay(
        day, keys, hourly, f, np.full(len(hourly), cutoff(day).timestamp() - 1800)
    )
    x = np.arange(len(keys))
    y = np.column_stack(
        (fday.wind_mwh + 8 * np.sin(n + 0.1 * x), -3 + 18 * np.cos(0.13 * x + n / 24))
    )
    vers = np.column_stack((keys + 3600, keys + 86400 + 3600))
    return SnapshotDay(fday, split, y, vers)


def block(start, n, role):
    return [fixture_start(start + i * DAY, role) for i in range(n)]


def blocks(nfit=35, ncal=109, nval=60):
    ds = {}
    start = date(2024, 1, 1)
    for role, n in (("fit", nfit), ("calibration", ncal), ("validation", nval)):
        ds[role] = block(start, n, role)
        start += DAY * (n + 8)
    bounds = {role: [str(days[0].day), str(days[-1].day)] for role, days in ds.items()}
    return ds, bounds


def record(d):
    f = d.features

    def stamp(t):
        return datetime.fromtimestamp(t, UTC).isoformat()

    return {
        "date": d.day.isoformat(),
        "split": d.split,
        "delivery_utc": list(map(stamp, f.keys)),
        "hourly_start_utc": list(map(stamp, f.hourly_keys)),
        "hourly_forecast_mw": f.hourly_forecast_mw.tolist(),
        "hourly_publish_utc": list(map(stamp, f.hourly_publish)),
        "targets": d.targets.tolist(),
        "target_version_utc": [list(map(stamp, ts)) for ts in d.version_utc],
    }


class SnapshotNumericalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds, cls.bounds = blocks()
        cls.val = cls.ds["validation"][0]
        cls.fitclk = cls.ds["calibration"][0].features.origin
        cls.calclk = cls.val.features.origin
        cls.models = _fit(cls.ds["fit"], cls.fitclk)
        cls.model = cls.models["windfor_residual"]
        cls.cal = Calibration.fit(cls.model, cls.ds["calibration"], cls.calclk)

    def test_hourly_forecast_share_and_contract_limit(self):
        for d, h in ((date(2025, 3, 30), 46), (date(2025, 10, 26), 50)):
            f = fixture_start(d, "validation").features
            np.testing.assert_equal(f.wind_mwh[::2], f.wind_mwh[1::2])
            self.assertEqual(len(f.hourly_keys), h // 2)
            f = replace(f, hourly_forecast_mw=np.full(h // 2, 24000.0))
            np.testing.assert_equal(f.wind_mwh, np.full(h, 60.0))
            np.testing.assert_equal(f.contract_basis_mwh, np.full(h, 50.0))
            with self.assertRaisesRegex(ValueError, "native UTC"):
                replace(f, hourly_keys=f.hourly_keys + 1800)
            with self.assertRaisesRegex(ValueError, "publication"):
                replace(f, hourly_publish=f.hourly_publish + 86400)
            with self.assertRaisesRegex(ValueError, "negative"):
                replace(f, hourly_forecast_mw=-f.hourly_forecast_mw)

    def test_strict_target_and_feature_schema(self):
        d = self.val
        mapping = record(d)
        np.testing.assert_equal(SnapshotDay.from_mapping(mapping).targets, d.targets)
        for key in ("price_lag", "outturn_lag", "contract_quote"):
            with self.assertRaisesRegex(ValueError, "unknown fields"):
                SnapshotDay.from_mapping(dict(mapping, **{key: 1}))
        with self.assertRaisesRegex(ValueError, "forbidden split"):
            SnapshotDay.from_mapping(dict(mapping, split="test"))
        stamp = [list(row) for row in d.version_utc]
        stamp[0][0] = float("nan")
        with self.assertRaises(ValueError):
            replace(d, version_utc=stamp)
        y = d.targets.copy()
        y[0, 0] = -0.001
        with self.assertRaisesRegex(ValueError, "negative"):
            replace(d, targets=y)
        self.assertGreater(d.targets[:, 0].max(), 50)
        self.assertLess(d.targets[:, 1].min(), 0)

    def test_forecast_draws_censor_only_negative_energy(self):
        original = self.val.features
        low = replace(
            original, hourly_forecast_mw=np.zeros_like(original.hourly_forecast_mw)
        )
        margins = self.model.predict(low)
        self.assertTrue(any(pair[0].bounds(0)[1] > 0 for pair in margins.slots))
        self.assertTrue(all(pair[0].quantile(0) >= 0 for pair in margins.slots))
        self.assertTrue(any(pair[1].quantile(0) < 0 for pair in margins.slots))
        self.assertGreater(
            self.model.predict(original).slots[0][0].quantile(0.99), 50.0
        )

    def test_late_revised_targets_are_blocked_per_stage(self):
        fit = list(self.ds["fit"])
        v = fit[0].version_utc.copy()
        v[0, 1] = self.fitclk.timestamp() + 1
        fit[0] = replace(fit[0], version_utc=v)
        with self.assertRaisesRegex(ValueError, "immature fit"):
            _fit(fit, self.fitclk)
        cal = list(self.ds["calibration"])
        v = cal[-1].version_utc.copy()
        v[0, 0] = self.calclk.timestamp() + 1
        cal[-1] = replace(cal[-1], version_utc=v)
        with self.assertRaisesRegex(ValueError, "immature calibration"):
            Calibration.fit(self.model, cal, self.calclk)

    def test_leave_earlier_seasonal_centres_by_version_timestamp(self):
        dates = block(date(2024, 3, 1), 12, "fit")
        after = cutoff(dates[-1].day + 10 * DAY)
        replay = []
        for i, d in enumerate(dates):
            v = d.version_utc.copy()
            # Day 1 gets an extreme price revision recorded after all other fit days.
            if i == 0:
                v[:, 1] = after.timestamp()
            y = d.targets.copy()
            y[:, 1] = 10000 if i == 0 else 7
            replay.append(replace(d, targets=y, version_utc=v))
        seasonal = _fit(replay, after)["seasonal"]
        self.assertGreater(len(seasonal.errors[1]["all"]), 250)
        np.testing.assert_equal(seasonal.errors[1]["all"], 0.0)
        # Reversing delivery and release ordering must never hide later available days.

    def test_independent_conditional_marginal_and_scenario_path(self):
        d = self.val
        f = d.features
        m = self.model.predict(f)
        cell = f.cells()[2]
        hist = [
            a.targets[i, 0] - a.features.hourly_forecast_mw[i // 2] / 400
            for a in self.ds["fit"]
            for i, c in enumerate(a.features.cells())
            if c == cell
        ]
        if len(hist) < 30:
            hist = [
                a.targets[i, 0] - a.features.hourly_forecast_mw[i // 2] / 400
                for a in self.ds["fit"]
                for i, c in enumerate(a.features.cells())
                if c[1] == cell[1]
            ]
        expected = np.sort(
            np.maximum(f.hourly_forecast_mw[1] / 400 + np.array(hist), 0)
        )
        self.assertAlmostEqual(
            m.slots[2][0].quantile(0.6), expected[int(np.ceil(0.6 * len(hist))) - 1]
        )
        bank = self.cal.windows(len(f.keys))
        paths = _couple(m, self.cal, bank, f.origin)
        self.assertGreater(paths.values[:, :, 0].max(), 50.0)
        self.assertLess(paths.values[:, :, 1].min(), 0.0)
        np.testing.assert_equal(
            _couple(m, self.cal, bank, f.origin).values, paths.values
        )
        salt = json.dumps(
            [1731, d.day.isoformat(), "common", "common", "common"],
            separators=(",", ":"),
        ).encode()
        g = np.random.Generator(
            np.random.PCG64(int.from_bytes(hashlib.sha256(salt).digest()[:8], "big"))
        )
        donors = g.integers(len(bank.dates), size=1000)
        tie = g.permutation(1000).argsort()
        which = 5
        for i, pair in enumerate(m.slots):
            for t, margin in enumerate(pair):
                vector = bank.pits[donors, i, t]
                r = sum(vector < vector[which]) + sum(
                    (vector == vector[which]) & (tie < tie[which])
                )
                target = (r + 0.5) / 1000
                atoms = margin.values
                levels = [
                    np.interp(k / len(atoms), self.cal.maps[t].x, self.cal.maps[t].y)
                    for k in range(1, len(atoms) + 1)
                ]
                self.assertEqual(
                    paths.values[which, i, t],
                    next(x for x, cdf in zip(atoms, levels) if cdf >= target),
                )
        for marker in (date(2024, 10, 27), date(2025, 3, 30)):
            f = fixture_start(marker, "validation").features
            bank = self.cal.windows(len(f.keys))
            self.assertTrue(bank.fallback)
            self.assertEqual(
                _couple(self.model.predict(f), self.cal, bank, f.origin).values.shape,
                (1000, len(f.keys), 2),
            )
        short = replace(
            self.cal,
            days=self.cal.days[:99],
            keys=self.cal.keys[:99],
            pits=self.cal.pits[:99],
        )
        with self.assertRaisesRegex(ValueError, "100 unique"):
            short.windows(48)

    def test_scalar_score_and_permit_before_files(self):
        d = self.val
        m = self.model.predict(d.features)
        p = _couple(m, self.cal, self.cal.windows(len(m.keys)), d.features.origin)
        stats, _ = score_day(m, self.cal, p, d, 1.0, (40, 5))
        # Independent empirical CRPS via direct all-pairs differences, across every slot.
        check = []
        for i, y in enumerate(d.targets[:, 1]):
            s = p.values[:, i, 1]
            check.append(
                np.mean(abs(s - y)) - 0.5 * np.mean(abs(s[:, None] - s[None, :]))
            )
        self.assertAlmostEqual(stats["P"]["crps"], np.mean(check))
        with self.assertRaises(ValueError):
            run_recovery_validation(
                projection_paths=None,
                permit={},
                trusted_permit_sha256="f" * 64,
                output_dir=None,
            )

    def test_validation_day_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            # A fixture may exercise a sparse synthetic calendar. Real entry must pass full sealed masks.
            ds = {**self.ds, "validation": self.ds["validation"][::10]}
            dest = Path(td) / "fixture"
            manifest = _run(
                ds,
                self.bounds,
                self.ds["validation"][-1].mature,
                output_dir=dest,
                scope="synthetic_fixture",
                parent_digest="fixture-test",
            )
            self.assertEqual(manifest["scope"], "synthetic_fixture")
            self.assertEqual(manifest["persistence"]["status"], "unavailable")
            self.assertEqual(
                manifest["validation_periods"],
                sum(len(x.features.keys) for x in ds["validation"]),
            )
            index = manifest["files_sha256"]
            for rel, digest in index.items():
                self.assertEqual(
                    hashlib.sha256((dest / rel).read_bytes()).hexdigest(), digest
                )


if __name__ == "__main__":
    if sys.argv[1:] == ["--pilot-fixture"]:
        ds, bounds = blocks(180, 120, 60)
        with tempfile.TemporaryDirectory() as temp:
            result = _run(
                ds,
                bounds,
                ds["validation"][-1].mature,
                output_dir=Path(temp) / "result",
                scope="synthetic_fixture",
                parent_digest="generated-pilot-fixture-v1.1",
            )
            print(
                json.dumps(
                    {
                        k: result[k]
                        for k in (
                            "scope",
                            "validation_periods",
                            "wall_seconds",
                            "fit_seconds",
                            "peak_rss_gib",
                        )
                    }
                )
            )
            print(
                "files:",
                len(result["files_sha256"]),
                "validation sha256:",
                result["files_sha256"]["validation.json"],
            )
    else:
        unittest.main()
