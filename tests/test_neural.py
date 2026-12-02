"""Numerical fixtures for the registered neural marginals. No market data is opened."""

import unittest
from datetime import date, timedelta

import numpy as np
from scipy.special import expit
from scipy.stats import lognorm, t

from isobar.diagnostics import score_day
from isobar.neural import (
    FEATURES,
    HurdleLognormal,
    SignedStudentT,
    feature_matrix,
    fit_neural,
    initialize,
    loss_gradient,
    negative_log_likelihood,
)
from isobar.recovery_models import _couple
from isobar.scenarios import Calibration, PITMap
from test_signal_models import fixture, fixture_day


class NeuralTests(unittest.TestCase):
    def test_mixed_likelihood_matches_scipy_and_all_head_derivatives(self):
        raw = np.array([[0.7, 0.3, -0.4, -0.8, 0.5], [-1.0, 1.2, 0.8, 0.3, 0.1]])
        targets = np.array([[0.0, -45.0], [60.0, 80.0]])
        values, derivative = negative_log_likelihood(raw, targets, 17.0, 25.0)
        for i, (a, mu, b, loc, c) in enumerate(raw):
            g, p = targets[i]
            sigma, scale = 0.01 + np.logaddexp(0, b), 0.01 + np.logaddexp(0, c)
            log_g = (
                np.log(expit(a))
                if g == 0
                else np.log(expit(-a)) + lognorm.logpdf(g, sigma, scale=np.exp(mu))
            )
            log_p = t.logpdf(p, 4, loc=17 + 25 * loc, scale=25 * scale)
            self.assertAlmostEqual(values[i], -0.5 * (log_g + log_p), places=12)
            for j in range(5):
                low, high = raw.copy(), raw.copy()
                low[i, j] -= 1e-5
                high[i, j] += 1e-5
                diff = (
                    negative_log_likelihood(high, targets, 17.0, 25.0)[0][i]
                    - negative_log_likelihood(low, targets, 17.0, 25.0)[0][i]
                ) / (2e-5)
                self.assertAlmostEqual(diff, derivative[i, j], places=8)

    def test_backprop_all_layers_and_equal_day_objective(self):
        rng = np.random.default_rng(22)
        observed = np.array([[0.0, -15.0], [1.0, 0.0], [40.0, 66.0]])
        x = rng.normal(size=(3, len(FEATURES)))
        # An illustrative one-slot day and two-slot day each get total weight 1/2.
        weights = np.array([0.5, 0.25, 0.25])
        params = initialize(rng)
        value, grad = loss_gradient(x, observed, weights, params, 3.0, 7.0)
        separate = [
            loss_gradient(x[[i]], observed[[i]], np.ones(1), params, 3.0, 7.0)[0]
            for i in range(3)
        ]
        self.assertAlmostEqual(value, np.mean([separate[0], np.mean(separate[1:])]))
        for k in params:
            direction = rng.normal(size=params[k].shape)
            lo = {**params, k: params[k] - 1e-6 * direction}
            hi = {**params, k: params[k] + 1e-6 * direction}
            difference = (
                loss_gradient(x, observed, weights, hi, 3.0, 7.0)[0]
                - loss_gradient(x, observed, weights, lo, 3.0, 7.0)[0]
            ) / 2e-6
            self.assertAlmostEqual(
                difference, float((grad[k] * direction).sum()), places=6
            )

    def test_atom_signed_support_and_calibrated_quantile_roundtrip(self):
        cal = PITMap.fit(np.array([0.1, 0.2, 0.5, 0.5, 0.6, 0.9]))
        g = HurdleLognormal(-0.4, 4.0, 0.7)
        p = SignedStudentT(-6.0, 15.0)
        mass = expit(-0.4)
        self.assertEqual(g.bounds(0.0), (0.0, mass))
        self.assertEqual(g.bounds(-1.0), (0.0, 0.0))
        self.assertEqual(g.quantile(cal.forward(mass), cal), 0.0)
        immediately_above = np.nextafter(mass, 1.0)
        self.assertGreater(g.quantile(immediately_above), 0.0)
        self.assertGreater(g.quantile(np.nextafter(cal.forward(mass), 1.0), cal), 0.0)
        concentrated = PITMap(
            np.array([0.0, np.nextafter(1.0, 0.0), 1.0]),
            np.array([0.0, 0.7, 1.0]),
            (0, 0),
        )
        # An interior inverse rounds to 1 in CDF coordinates, although its survival is positive.
        self.assertEqual(concentrated.inverse(0.9995), 1.0)
        self.assertTrue(np.isfinite(g.quantile(0.9995, concentrated)))
        self.assertTrue(np.isfinite(p.quantile(0.9995, concentrated)))
        self.assertGreater(g.quantile(0.99), 50.0)
        for probability in (0.6, 0.9, 0.999):
            self.assertAlmostEqual(
                cal.forward(g.bounds(g.quantile(probability, cal))[1]),
                probability,
                places=10,
            )
        for probability in (0.001, 0.1, 0.8, 0.99):
            self.assertAlmostEqual(
                cal.forward(p.bounds(p.quantile(probability, cal))[0]),
                probability,
                places=9,
            )
        np.testing.assert_equal(p.quantile([0.0, 1.0]), [-np.inf, np.inf])
        np.testing.assert_equal(g.quantile([0.0, 1.0]), [0.0, np.inf])
        self.assertLess(p.quantile(0.05), 0.0)
        for marginal in (g, p):
            with self.assertRaises(ValueError):
                marginal.quantile([-0.1])

    def test_dst_coordinates_weekend_and_cutoff(self):
        for d, n in [(date(2024, 3, 31), 46), (date(2024, 10, 27), 50)]:
            f = fixture_day(d, "validation").features
            x = feature_matrix(f)
            self.assertEqual(x.shape, (n, 8))
            np.testing.assert_array_equal(x[:, 0], f.wind_mwh)
            np.testing.assert_array_equal(x[:, -1], np.tile([0, 30], n // 2))
            np.testing.assert_array_equal(x[:, 5], np.ones(n))
            np.testing.assert_allclose(np.diff(x[:, 6]), 0.5)
            np.testing.assert_allclose(x[:, 1] ** 2 + x[:, 2] ** 2, 1.0)

    def test_fixture_fit_determinism_stage_gates_and_frozen_scenario_interface(self):
        days, _ = fixture(17, 109, 1)
        asof = days["calibration"][0].features.origin
        m = fit_neural(days["fit"], asof)
        replay = fit_neural(days["fit"], asof)
        self.assertEqual(len(m.epoch_nll), 20)
        for k, a in m.artifact_arrays().items():
            np.testing.assert_array_equal(a, replay.artifact_arrays()[k])
        np.testing.assert_allclose(
            m.x_mean,
            np.concatenate([feature_matrix(row.features) for row in days["fit"]]).mean(
                axis=0
            ),
        )
        self.assertEqual(
            m.price_mean,
            np.concatenate([row.targets for row in days["fit"]])[:, 1].mean(),
        )
        with self.assertRaises(ValueError):
            fit_neural(days["calibration"], asof)
        with self.assertRaises(ValueError):
            fit_neural(days["fit"], days["fit"][-1].mature - timedelta(seconds=1))
        with self.assertRaises(ValueError):
            m.predict(days["fit"][0].features)
        d = days["validation"][0]
        cal = Calibration.fit(m, days["calibration"], d.features.origin)
        dist = m.predict(d.features)
        scenarios = _couple(
            dist, cal, cal.windows(len(d.features.keys)), d.features.origin
        )
        self.assertEqual(scenarios.values.shape, (1000, 48, 2))
        self.assertTrue((scenarios.values[:, :, 0] >= 0).all())
        stats, _ = score_day(dist, cal, scenarios, d, 20.0, (40.0, 15.0))
        self.assertTrue(np.isfinite(stats["multivariate"]["joint_energy_score"]))
        self.assertTrue(np.isfinite(stats["G"]["pinball"]))


if __name__ == "__main__":
    unittest.main()
