"""Independent hand and decimal reference checks for the Phase 4 optimiser."""

import importlib.util
import unittest
from datetime import date, timedelta
from fractions import Fraction as F
from pathlib import Path

import numpy as np

from isobar.calendar import cutoff, slots
from isobar.decision import basis_mwh, cashflows, fixed_contracts, nondominated, optimise, risk, tail_donors


def reference_es(loss, mass):
    # Independent convex threshold characterisation, enumerating every loss atom.
    return min(v + 20 * sum(w * max(0, x - v) for x, w in zip(loss, mass)) for v in loss)


def predict_script():
    spec = importlib.util.spec_from_file_location("predict", Path(__file__).resolve().parents[1] / "docs/phase-4/predict.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DecisionTests(unittest.TestCase):
    def test_cashflow_four_quadrants_and_unbounded_energy(self):
        # One 25 MWh contract at 70. No generation cap on the 65 MWh case.
        for generation, price, cashout in [(5, -30, 600), (65, -30, -1200), (5, 40, -800), (65, 40, 1600)]:
            total, residual = cashflows([generation], [price], [25], 70)
            self.assertEqual(residual, cashout)
            self.assertEqual(total, 1750 + cashout)
        np.testing.assert_array_equal(basis_mwh([-400, 0, 400, 20000, 30000]), [0, 0, 1, 50, 50])
        np.testing.assert_array_equal(fixed_contracts(np.zeros(50))["constant"], np.full(50, 25))

    def test_dst_and_native_asof_and_private_input_only(self):
        script = predict_script()
        for day, n in [(date(2025, 3, 30), 46), (date(2025, 10, 26), 50), (date(2025, 9, 1), 48)]:
            ts = slots(day)
            row = {"date": str(day), "delivery_utc": [t.isoformat() for t in ts],
                   "native_start_utc": [t.replace(minute=0).isoformat() for t in ts],
                   "offset_minutes": [t.minute for t in ts], "publish_utc": [cutoff(day).isoformat()] * n,
                   "signal_version": ["v"] * n, "signal_mw": [10000] * n}
            features = script.features(row)
            np.testing.assert_array_equal(features.contract_basis_mwh, np.full(n, 25))
            rev, residual = cashflows(np.full(n, 80), np.full(n, -10), features.contract_basis_mwh, 70)
            self.assertEqual((rev, residual), (n * 1200, -550 * n))
            for changed in (dict(targets=[0]), dict(publish_utc=[(cutoff(day) + timedelta(seconds=1)).isoformat()] * n),
                            dict(signal_version=["v", "w"] * (n // 2)), dict(signal_mw=[10000, 10001] * (n // 2))):
                with self.assertRaises(ValueError):
                    script.features({**row, **changed})

    def test_weighted_exact_tail_var_and_tie_allocation(self):
        for values, pcts in [([-13, 0, 25, 100], [90, 6, 3, 1]), ([2, 2, 5], [48, 48, 4]),
                             ([-2, 0, 7], [94, 1, 5]), ([5, 5, 5], [0, 1, 99])]:
            weights = [F(p, 100) for p in pcts]
            expected = reference_es(values, weights)
            _, var, es = risk(-np.array(values), list(map(float, weights)))
            cumulative = F(0)
            for loss, w in sorted(zip(values, weights)):
                cumulative += w
                if cumulative >= F(95, 100):
                    break
            self.assertEqual(var[0], loss)
            self.assertAlmostEqual(es[0], float(expected), places=10)
        for n in (1, 2, 19, 20, 21, 46, 90, 365, 1000):
            values = [(i * 5) % 29 for i in range(n)]
            # Direct descent integrates only the worst 1/20 probability mass.
            remaining, summed = F(1, 20), F(0)
            for value in sorted(values, reverse=True):
                take = min(remaining, F(1, n))
                summed += take * value
                remaining -= take
                if not remaining:
                    break
            _, _, es = risk(-np.array(values), np.full(n, 1/n))
            self.assertAlmostEqual(es[0], float(summed * 20))
        result = tail_donors([0, 0, 1], [0.02, 0.08, 0.9], [0, 1, 2])
        self.assertEqual(result["distinct"], 2)
        self.assertAlmostEqual(result["largest_share"], .8)
        self.assertAlmostEqual(result["effective"], 1 / (.2**2 + .8**2))

    def test_independent_direct_slot_ledger_and_full_frontier(self):
        prices = [[-25, 5], [240, -10], [45, 78], [98, 90], [0, 0]]
        gen = [[65, 0], [10, 55], [50, 30], [2, 3], [0, 100]]
        weights = [F(i, 100) for i in (1, 2, 32, 40, 25)]
        basis = [15, 47]
        paths = np.stack([gen, prices], axis=-1)
        for strike in (50, 70, 90):
            selected, frontier, mean, es, grid = optimise(paths, list(map(float, weights)), basis, strike)
            expected_mean, expected_es = [], []
            for pct in range(101):
                c = [F(pct * b, 100) for b in basis]
                revenue = [sum(strike * ct + p * (g - ct) for ct, g, p in zip(c, gs, ps))
                           for gs, ps in zip(gen, prices)]
                expected_mean.append(sum(w * v for w, v in zip(weights, revenue)))
                expected_es.append(reference_es([-v for v in revenue], weights))
                np.testing.assert_allclose(grid[pct], list(map(float, revenue)), rtol=0, atol=1e-10)
            np.testing.assert_allclose(mean, list(map(float, expected_mean)), atol=1e-10, rtol=0)
            np.testing.assert_allclose(es, list(map(float, expected_es)), atol=1e-10, rtol=0)
            f = [i for i in range(101) if not any(expected_mean[j] >= expected_mean[i]
                 and expected_es[j] <= expected_es[i] and (expected_mean[j], expected_es[j])
                 != (expected_mean[i], expected_es[i]) for j in range(101))]
            self.assertEqual(frontier.tolist(), f)
            for k, row in selected.items():
                utilities = [m - F(k) * e for m, e in zip(expected_mean, expected_es)]
                best = next(i for i, u in enumerate(utilities) if max(utilities) - u <= F(1, 100))
                self.assertEqual(row["hedge_pct"], best)
                np.testing.assert_allclose(row["contract"], [float(F(best * b, 100)) for b in basis])

    def test_boundary_tolerance_degenerate_and_invalid(self):
        def choose(prices, basis, strike=70):
            paths = np.stack([np.zeros_like(prices), prices], axis=-1)
            return optimise(paths, np.full(len(paths), 1/len(paths)), basis, strike)
        for p, h in [(70, 0), (120, 0), (-25, 100), (69, 99)]:
            selected, front, *_ = choose([[p]], [1])
            self.assertEqual(selected["0.00"]["hedge_pct"], h)
            if p == 70:
                self.assertEqual(front.tolist(), list(range(101)))
        selected, *_ = choose([[1000, -1000]], [0, 0])
        self.assertTrue(all(row["hedge_pct"] == 0 for row in selected.values()))
        for bad in ([[np.nan]], [[np.inf]]):
            with self.assertRaises(ValueError):
                choose(bad, [25])
        for w in ([-1, 2], [0.1, 0.1], [np.nan, 1]):
            with self.assertRaises(ValueError):
                risk([1, 2], w)
        self.assertEqual(nondominated(np.array([2, 2, 1]), np.array([1, 1, 2])).tolist(), [0, 1])

    def test_constructed_drought_storm_ramps_dependence_and_missing_release(self):
        # Illustrative stresses under identical price and G marginals.
        g = np.array([0, 60, 0, 60])
        prices = np.array([400, -30, 400, -30])
        basis = basis_mwh([8000, 30000, 8000, 30000])
        dry, _ = cashflows(g, prices, basis, 70)
        reversed_pairing, _ = cashflows(g, prices[::-1], basis, 70)
        self.assertEqual(basis.tolist(), [20, 50, 20, 50])
        self.assertEqual(dry, 2 * (70 * 70 - 20 * 400 - 10 * 30))
        self.assertEqual(reversed_pairing, 2 * (70 * 70 + 20 * 30 + 10 * 400))
        self.assertGreater(reversed_pairing, dry)
        with self.assertRaises(ValueError):
            predict_script().features({"date": "2025-02-01"})

    def test_frozen_worker_fixture_and_deterministic_commitments(self):
        """Real serialization/restore and whole forecast-to-decisions flow on invented data."""
        import hashlib
        import json
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import patch

        from isobar.freeze import canonical_bytes
        from isobar.neural import FEATURES, NeuralReference, initialize
        from isobar.recovery_models import _couple
        from isobar.references import calendar
        from isobar.scenarios import Calibration, PITMap
        from isobar.signal_models import OffsetResidual
        from test_signal_models import fixture_day, record

        script = predict_script()
        rng = np.random.default_rng(234)
        dates = [date(2025, 1, 1) + timedelta(days=i) for i in range(120)]
        val = fixture_day(date(2025, 8, 1), "validation")
        test = fixture_day(date(2025, 10, 26), "validation")
        train = fixture_day(date(2024, 1, 1), "fit")
        fit_at, cal_at = cutoff(dates[0]), val.features.origin
        raw = np.sort(rng.uniform(-9, 9, 80))
        errors = {f"offset_{v}": raw for v in (0, 30)} | {"all": raw}
        reference = OffsetResidual("windfor_residual", fit_at,
                                   {(w, s): ([20, -2], ["all", "all"]) for w in (0, 1) for s in range(48)},
                                   (errors, errors))
        p = initialize(rng)
        neural = NeuralReference(fit_at, p, np.zeros(len(FEATURES)), np.ones(len(FEATURES)), 5, 5, np.zeros(20))
        identity = PITMap(np.array([0., 1.]), np.array([0., 1.]), (0, 0))
        keys = tuple(calendar(d) for d in dates)
        pits = tuple(rng.uniform(0, 1, size=(len(k), 2)) for k in keys)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root / "inputs"
            inputs.mkdir()
            for role, obj in (("fit", [record(train)]), ("validation", [record(val)]), ("calibration", [])):
                (inputs / (role + ".json")).write_bytes(canonical_bytes(obj))
            permit = {
                "boundaries": {"calibration": [str(dates[0]), str(dates[-1])], "validation": [str(val.day)] * 2},
                "eligible_days": {"fit": [str(train.day)], "calibration": list(map(str, dates)),
                                  "validation": [str(val.day)], "test": [str(test.day)]},
                "projection_sha256": {p.stem: script.file_sha(p) for p in inputs.iterdir()},
            }
            (inputs / "permit.json").write_bytes(canonical_bytes(permit))
            maps = {}
            for model in (reference, neural):
                folder = root / model.name
                dest = (folder / model.name) if model is reference else folder
                dest.mkdir(parents=True)
                cal = Calibration(model.name, cal_at, (identity, identity), tuple(dates), keys, pits)
                np.savez_compressed(dest / "fit.npz", **model.artifact_arrays())
                np.savez_compressed(dest / "calibration.npz", **cal.artifact_arrays())
                sc = _couple(model.predict(val.features), cal, cal.windows(48), val.features.origin)
                np.savez_compressed(dest / f"{val.day}.npz", paths=sc.values, keys=sc.keys,
                                    donor_indices=sc.donor_indices, weights=sc.weights)
                artifact_map = {str(p.relative_to(folder)): script.file_sha(p) for p in dest.glob("*.npz")}
                maps[model.name] = hashlib.sha256(canonical_bytes(artifact_map)).hexdigest()
                manifest = {"files_sha256" if model is reference else "sha256": artifact_map}
                (folder / "manifest.json").write_text(json.dumps(manifest))
            args = SimpleNamespace(bundle=inputs, baseline=root / reference.name, neural=root / neural.name,
                                   split="validation", predictors=None, predictors_sha256=None)
            with patch.object(script, "PARENT_PERMIT", script.file_sha(inputs / "permit.json")), patch.object(script, "MAP_SHA", maps):
                def run(folder_name):
                    out = root / folder_name
                    out.mkdir()
                    return script.run(args, out)
                result = run("replay")
                self.assertTrue(all(x["validation_path_replays"] == 1 for x in result["verification"].values()))
                args.split = "test"
                args.predictors = root / "predictors.json"
                args.predictors.write_bytes(canonical_bytes([{k:v for k,v in record(test).items() if k in script.PREDICTORS}]))
                args.predictors_sha256 = script.file_sha(args.predictors)
                first, second = run("test1"), run("test2")
                self.assertEqual(first["files_sha256"], second["files_sha256"])
                row = json.loads((root / "test1/decisions.jsonl").read_bytes())
                self.assertEqual(len(row["basis"]), 50)
                self.assertEqual(set(row["models"]), {"neural", "windfor_residual"})
                for name, strikes in row["models"].items():
                    self.assertEqual(set(strikes), {"50", "70", "90"})
                    for k, opts in strikes.items():
                        self.assertEqual(set(opts), {"0.00", "0.10", "0.25", "0.50", "1.00"})
                        for opt in opts.values():
                            np.testing.assert_equal(opt["contract"], np.array(row["basis"]) * (opt["hedge_pct"] / 100))
                        self.assertEqual(set(row["fixed_var_loss"][name][k]), {"none", "constant", "full"})
                args.predictors_sha256 = "0" * 64
                with self.assertRaisesRegex(ValueError, "Digest mismatch"):
                    run("tampered")
