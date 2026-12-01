"""Invented observations exercise the numerical pipeline; these are not market data."""

import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from functools import lru_cache
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from isobar.calendar import at as london_time
from isobar.diagnostics import empirical_crps, run_validation, score_day
from isobar.references import (
    DayFeatures,
    LONDON,
    Marginal,
    ReferenceDay,
    calendar,
    fit_references,
)
from isobar.scenarios import Calibration, PITMap, couple, randomized_pits


@lru_cache(maxsize=800)
def invented_delivery(day):
    keys = calendar(day)
    position = np.arange(len(keys))
    age = (day - date(2024, 1, 1)).days
    basis = 18 + 7 * np.sin(position * 0.12) + age % 6
    generation = np.clip(basis + 6 * np.cos(position * 0.16 + age), 0, 50)
    price = -8 + 22 * np.sin(age * 0.09 + position * 0.13) + 0.05 * age
    return keys, basis, np.column_stack((generation, price))


def fixture_day(day, split):
    keys, basis, actual = invented_delivery(day)
    h = len(keys)
    cutoff = london_time(day - timedelta(days=1), 10).timestamp()
    # Every invented observation has a two-day release delay. Look up actual
    # earlier UTC keys; retain same-fold preference on repeated clock hours.
    by_wall = {}
    for age in range(1, 15):
        old_keys, _, old_actual = invented_delivery(day - timedelta(days=age))
        for i, key in enumerate(old_keys):
            if key + 2 * 86400 <= cutoff:
                wall = datetime.fromtimestamp(int(key), LONDON)
                by_wall.setdefault((wall.hour, wall.minute), []).append(
                    (wall.fold, len(old_keys) == 48, key, old_actual[i])
                )
    lag_keys, lags = [], []
    for key in keys:
        wall = datetime.fromtimestamp(int(key), LONDON)
        candidates = [
            (fold == wall.fold, old_key, value)
            for fold, ordinary, old_key, value in by_wall[wall.hour, wall.minute]
            if fold == wall.fold or ordinary
        ]
        _, old_key, value = max(candidates, key=lambda item: item[:2])
        lag_keys.append([old_key, old_key])
        lags.append(value)
    features = DayFeatures(
        day,
        keys,
        basis,
        np.asarray(lags),
        lag_keys,
        np.full(h, cutoff),
    )
    release = np.tile((keys + 2 * 86400)[:, None], (1, 2))
    return ReferenceDay(features, split, actual, release)


def series(start, count, split):
    return [fixture_day(start + timedelta(days=i), split) for i in range(count)]


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fit = series(date(2023, 12, 1), 56, "fit")
        cls.cal = series(cls.fit[-1].day + timedelta(days=10), 110, "calibration")
        cls.val = series(cls.cal[-1].day + timedelta(days=10), 7, "validation")
        cls.fit_cutoff = cls.cal[0].features.origin
        cls.cal_cutoff = cls.val[0].features.origin
        cls.models = fit_references(cls.fit, cls.fit_cutoff)
        cls.model = cls.models["official_residual"]
        cls.margins = cls.model.predict(cls.val[0].features)
        cls.calibrator = Calibration.fit(cls.model, cls.cal, cls.cal_cutoff)

    def test_fixture_lags_replay_prior_released_observations(self):
        d = self.val[0]
        for idx, key in enumerate(d.features.lag_keys[:, 0]):
            local = datetime.fromtimestamp(key, LONDON)
            keys, _, observations = invented_delivery(local.date())
            np.testing.assert_array_equal(
                d.features.lags[idx], observations[list(keys).index(key)]
            )
            self.assertLessEqual(key + 2 * 86400, d.features.origin.timestamp())

    def test_signed_prices_and_physical_observations(self):
        d = self.val[0]
        self.assertTrue((d.targets[:, 1] < 0).any())
        bad = d.targets.copy()
        bad[1, 0] = 50.01
        with self.assertRaisesRegex(ValueError, "observation"):
            replace(d, targets=bad)
        self.assertFalse(d.targets.flags.writeable)
        with self.assertRaises(ValueError):
            d.targets.flags.writeable = True
        f = replace(d.features, basis=np.full(len(d.features.keys), 50.0))
        marginal = self.model.predict(f).slots[0][0]
        self.assertEqual(marginal.quantile(1), 50)
        self.assertGreater(marginal.bounds(50)[1] - marginal.bounds(50)[0], 0)

    def test_release_bounds_and_holdout_block(self):
        d = self.fit[0]
        with self.assertRaisesRegex(ValueError, "postdates"):
            replace(d.features, feature_available=d.features.feature_available + 1)
        with self.assertRaisesRegex(ValueError, "14-day"):
            replace(d.features, lag_keys=d.features.lag_keys - 14 * 86400)
        with self.assertRaisesRegex(ValueError, "test"):
            replace(d, split="test")
        with self.assertRaisesRegex(ValueError, "vintage"):
            replace(
                d, target_available=np.full(d.targets.shape, d.mature.timestamp() + 1)
            )
        with self.assertRaisesRegex(ValueError, "immature"):
            fit_references(self.fit, self.fit[-1].mature - timedelta(seconds=1))
        with self.assertRaisesRegex(ValueError, "wrong-split"):
            fit_references(self.fit + self.cal, self.cal_cutoff)
        with self.assertRaisesRegex(ValueError, "newer"):
            self.model.predict(d.features)

    def test_empirical_reference_and_sparse_backoff(self):
        d = self.val[0]
        slot = 2
        all_hist = [
            (prev.features.basis[i], y[0])
            for prev in self.fit
            for i, (cell, y) in enumerate(zip(prev.features.cells(), prev.targets))
            if cell[1] == d.features.cells()[slot][1]
        ]
        cell_hist = [
            (prev.features.basis[i], y[0])
            for prev in self.fit
            for i, (cell, y) in enumerate(zip(prev.features.cells(), prev.targets))
            if cell == d.features.cells()[slot]
        ]
        hist = cell_hist if len(cell_hist) >= 30 else all_hist
        expected = sorted(
            max(0, min(50, d.features.basis[slot] + (a - f))) for f, a in hist
        )
        observed = self.margins.slots[slot][0]
        self.assertAlmostEqual(
            expected[int(np.ceil(0.25 * len(expected))) - 1], observed.quantile(0.25)
        )
        check = self.model.predict(self.val[-1].features)
        self.assertTrue(
            any(
                "slot_" in key
                for item in check.pool_levels + self.margins.pool_levels
                for key in item
            )
            or any(
                "slot_" in k
                for d in self.val
                for item in self.model.predict(d.features).pool_levels
                for k in item
            )
        )
        self.assertEqual(
            _independent_digest(self.models["persistence"].errors[0]["all"]),
            _independent_digest(
                np.sort(
                    np.concatenate(
                        [
                            prev.targets[:, 0] - prev.features.lags[:, 0]
                            for prev in self.fit
                        ]
                    )
                )
            ),
        )

    def test_chronological_seasonal_centre_excludes_unmatured_extreme(self):
        days = series(date(2024, 1, 1), 11, "fit")
        days = [
            replace(
                d,
                targets=np.tile(
                    [20.0, 10000.0 if i in (6, 7, 8) else 10.0],
                    (len(d.features.keys), 1),
                ),
            )
            for i, d in enumerate(days)
        ]
        model = fit_references(days, days[-1].mature)
        # First eligible residual day is Jan 10: Jan 1's D+7 noon vintage precedes Jan 9 10:00.
        # Both residual days (Jan 10/11) have a mature seasonal centre of £10.
        errors = model["seasonal"].errors[1]["all"]
        self.assertEqual(len(errors), 96)
        np.testing.assert_equal(errors, np.zeros(96))

    def test_atoms_calibration_and_pit(self):
        finite = Marginal(np.array([-2.0, 1.0, 1.0, 7.0]))
        self.assertEqual(finite.bounds(1), (0.25, 0.75))
        # 0.07 * 100 rounds above 7 on binary64. The left inverse is atom 7.
        self.assertEqual(Marginal(np.arange(1.0, 101.0)).quantile(0.07), 7.0)
        self.assertEqual(finite.quantile(0.75), 1.0)
        self.assertEqual(finite.quantile(0.75001), 7.0)
        fit_map = PITMap.fit([0.0, 0.25, 0.25, 0.5, 1.0])
        np.testing.assert_allclose(fit_map.forward([0, 0.25, 0.5, 1]), [0, 0.4, 0.7, 1])
        np.testing.assert_allclose(
            fit_map.inverse(fit_map.forward([0.31, 0.8])), [0.31, 0.8]
        )
        self.assertEqual(fit_map.endpoint_counts, (1, 1))
        d = self.cal[0]
        marg = self.model.predict(d.features)
        pit = randomized_pits(marg, d.targets)
        np.testing.assert_array_equal(pit, randomized_pits(marg, d.targets))
        self.assertTrue(np.all((pit >= 0) & (pit <= 1)))

    def test_calendar_donor_support_and_replay(self):
        for h in (46, 48, 50):
            bank = self.calibrator.windows(h)
            self.assertGreaterEqual(len(set(bank.dates)), 100)
            self.assertEqual(bank.pits.shape, (len(bank.dates), h, 2))
            self.assertEqual(bank.fallback, h != 48)
        partial = replace(
            self.calibrator,
            days=self.calibrator.days[:99],
            keys=self.calibrator.keys[:99],
            pits=self.calibrator.pits[:99],
        )
        with self.assertRaisesRegex(ValueError, "100 unique"):
            partial.windows(46)
        d = self.val[0]
        bank = self.calibrator.windows(len(d.features.keys))
        simulated = couple(self.margins, self.calibrator, bank, d.features.origin)
        replay = couple(self.margins, self.calibrator, bank, d.features.origin)
        np.testing.assert_array_equal(simulated.values, replay.values)
        self.assertAlmostEqual(np.sum(simulated.weights), 1.0)
        # Independent lexicographic reconstruction of a single complete path.
        payload = json.dumps(
            [1731, str(d.day), "common", "common", "common"], separators=(",", ":")
        )
        seed = int.from_bytes(hashlib.sha256(payload.encode()).digest()[:8], "big")
        g = np.random.Generator(np.random.PCG64(seed))
        draws = g.integers(len(bank.dates), size=1000)
        tie_order = g.permutation(1000).argsort()
        row = 12
        for i in range(len(d.features.keys)):
            for t in (0, 1):
                p = bank.pits[draws, i, t]
                rank = np.sum(p < p[row]) + np.sum(
                    (p == p[row]) & (tie_order < tie_order[row])
                )
                u = np.interp(
                    (rank + 0.5) / 1000,
                    self.calibrator.maps[t].y,
                    self.calibrator.maps[t].x,
                )
                support = self.margins.slots[i][t].values
                self.assertEqual(
                    simulated.values[row, i, t],
                    support[max(0, int(np.ceil(u * len(support))) - 1)],
                )
        with self.assertRaisesRegex(ValueError, "mismatch"):
            couple(
                self.margins,
                self.calibrator,
                replace(bank, model="seasonal"),
                d.features.origin,
            )

    def test_dst_paths_and_alignment(self):
        for day, h in [(date(2024, 10, 27), 50), (date(2025, 3, 30), 46)]:
            d = fixture_day(day, "validation")
            marginal = self.model.predict(d.features)
            scenario = couple(
                marginal, self.calibrator, self.calibrator.windows(h), d.features.origin
            )
            self.assertEqual(scenario.values.shape, (1000, h, 2))
            np.testing.assert_equal(scenario.keys, calendar(day))
            with self.assertRaisesRegex(ValueError, "unaligned"):
                score_day(
                    marginal,
                    self.calibrator,
                    replace(scenario, keys=scenario.keys[::-1]),
                    d,
                    1,
                    (10, 20),
                )

    def test_independent_crps_and_validation_score(self):
        s = np.array([-3.0, 1.0, 4.0, 8.0])
        y = 2
        expected = (
            sum(abs(x - y) for x in s) / 4 - sum(abs(a - b) for a in s for b in s) / 32
        )
        self.assertAlmostEqual(empirical_crps(s, y), expected)
        d = self.val[0]
        scenarios = couple(
            self.margins,
            self.calibrator,
            self.calibrator.windows(48),
            d.features.origin,
        )
        metrics, arrays = score_day(
            self.margins, self.calibrator, scenarios, d, 10.0, (5.0, 20.0)
        )
        independently = []
        for i in range(len(d.features.keys)):
            for j, q in enumerate((0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)):
                err = d.targets[i, 1] - arrays["quantiles"][i, 1, j]
                independently.append(q * err if err >= 0 else (q - 1) * err)
        self.assertAlmostEqual(
            metrics["P"]["pinball"], sum(independently) / len(independently)
        )

    def test_real_entry_requires_independent_permit_before_input_read(self):
        with self.assertRaisesRegex(ValueError, "approved fit permit"):
            run_validation(
                None,
                None,
                None,
                fit_asof_utc=None,
                calibration_asof_utc=None,
                output_dir=None,
                scope="qualified_historical_validation",
                freeze_id="1" * 64,
                expected_validation_dates=None,
            )

    def test_private_fixture_runner(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "example"
            params = dict(
                fit_asof_utc=self.fit_cutoff,
                calibration_asof_utc=self.cal_cutoff,
                output_dir=out,
                scope="synthetic_fixture",
                freeze_id="1" * 64,
                expected_validation_dates=[d.day for d in self.val],
            )
            manifest = run_validation(self.fit, self.cal, self.val, **params)
            self.assertEqual(manifest["scope"], "synthetic_fixture")
            self.assertEqual(manifest["validation_days"], 7)
            self.assertEqual(manifest["validation_periods"], 336)
            file = "official_residual/fit.npz"
            self.assertEqual(
                manifest["files_sha256"][file],
                hashlib.sha256((out / file).read_bytes()).hexdigest(),
            )
            with np.load(out / file, allow_pickle=False) as obj:
                np.testing.assert_equal(obj["error_0_all"], self.model.errors[0]["all"])
            with self.assertRaises(FileExistsError):
                run_validation(self.fit, self.cal, self.val, **params)
            params["expected_validation_dates"] = [self.val[0].day]
            with self.assertRaisesRegex(ValueError, "calendar mismatch"):
                run_validation(self.fit, self.cal, self.val, **params)


def _independent_digest(a):
    return hashlib.sha256(np.asarray(a, dtype="<f8").tobytes()).hexdigest()


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--duration-fixture"]:
        fit = series(date(2023, 1, 1), 365, "fit")
        calibration = series(fit[-1].day + timedelta(days=9), 180, "calibration")
        validation = series(calibration[-1].day + timedelta(days=9), 90, "validation")
        with tempfile.TemporaryDirectory() as directory:
            receipt = run_validation(
                fit,
                calibration,
                validation,
                fit_asof_utc=calibration[0].features.origin,
                calibration_asof_utc=validation[0].features.origin,
                output_dir=Path(directory) / "private-fixture",
                scope="synthetic_fixture",
                freeze_id=hashlib.sha256(b"phase2-duration-fixture-1").hexdigest(),
                expected_validation_dates=[d.day for d in validation],
            )
            keys = (
                "scope",
                "fit_days",
                "calibration_days",
                "validation_days",
                "validation_periods",
                "fit_seconds",
                "wall_seconds",
                "peak_rss_gib",
            )
            print(
                json.dumps(
                    {
                        **{k: receipt[k] for k in keys},
                        "checked_private_artifacts": len(receipt["files_sha256"]),
                        "official_model_sha256": receipt["files_sha256"][
                            "official_residual/fit.npz"
                        ],
                        "official_calibration_sha256": receipt["files_sha256"][
                            "official_residual/calibration.npz"
                        ],
                        "scores_sha256": receipt["files_sha256"]["scores.json"],
                    },
                    indent=2,
                )
            )
    else:
        unittest.main()
