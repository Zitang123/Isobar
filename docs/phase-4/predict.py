"""Private predictor worker. Restores frozen v1.2 forecasts; emits no test outcomes."""
import argparse
import hashlib
import json
import os
import tempfile
import time
from contextlib import ExitStack
from datetime import date
from pathlib import Path

import numpy as np

from isobar.calendar import cutoff
from isobar.decision import STRIKES, basis_mwh, cashflows, fixed_contracts, optimise, risk, tail_donors
from isobar.diagnostics import _rss_gib
from isobar.freeze import canonical_bytes, sha256
from isobar.neural import FEATURES, NeuralReference
from isobar.references import instants, readonly
from isobar.recovery_models import _couple
from isobar.scenarios import Calibration, PITMap
from isobar.signal_models import HourStartFeatures, OffsetResidual

ROOT = Path(__file__).resolve().parents[2]
PREDICTORS = {"date", "delivery_utc", "native_start_utc", "offset_minutes", "publish_utc", "signal_version", "signal_mw"}
PARENT_PERMIT = "9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87"
MAP_SHA = {
    "windfor_residual": "65f1338144c7e40e06475c9abe694d2d2659735fe8edf82fb3e619a40dbced92",
    "neural": "ca3c984c8b93a6919426e2654bab5dec636d9a218222f4c5367129d9b5b2c804",
}


def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify(path, expected):
    if file_sha(path) != expected:
        raise ValueError(f"Digest mismatch: {path.name}")
    return path


def array_sha(array, dtype):
    """Hash C-order little-endian data preceded by canonical shape and dtype and a LF."""
    a = np.ascontiguousarray(array, dtype=dtype)
    head = canonical_bytes({"shape": list(a.shape), "dtype": a.dtype.str})
    return hashlib.sha256(head + b"\n" + a.tobytes()).hexdigest()


def features(row):
    if set(row) != PREDICTORS:
        raise ValueError("Only the seven predictor fields may enter inference")
    keys, native, pub = (instants(row[k]) for k in ("delivery_utc", "native_start_utc", "publish_utc"))
    mw = readonly(row["signal_mw"], (len(keys),))
    if (pub.shape != keys.shape or not np.array_equal(pub[::2], pub[1::2])
            or not np.array_equal(mw[::2], mw[1::2])):
        raise ValueError("Different releases or values within identical native hour")
    return HourStartFeatures(date.fromisoformat(row["date"]), keys, native[::2], mw[::2],
                             pub[::2], native, row["offset_minutes"], row["signal_version"])


def restore(name, directory, fit_asof, cal_asof):
    key = "files_sha256" if name == "windfor_residual" else "sha256"
    digests = json.loads((directory / "manifest.json").read_bytes())[key]
    if sha256(canonical_bytes(digests)) != MAP_SHA[name]:
        raise ValueError(f"Unrecognised {name} artifact map")
    prefix = "windfor_residual/" if name == "windfor_residual" else ""

    def artifact(filename):
        rel = prefix + filename
        return verify(directory / rel, digests[rel])

    with np.load(artifact("fit.npz"), allow_pickle=False) as data:
        if name == "windfor_residual":
            tables = tuple({k[8:]: data[k] for k in data.files if k.startswith(f"error_{i}_")}
                           for i in (0, 1))
            centres, pools = data["centres"], data["centre_pools"]
            lookup = {divmod(i, 48): (centres[i], pools[i]) for i in range(96)}
            model = OffsetResidual(name, fit_asof, lookup, tables)
        else:
            if tuple(data["feature_names"]) != tuple(FEATURES):
                raise ValueError("Frozen feature order mismatch")
            pars = {f"{k}{i}": data[f"{k}{i}"] for k in ("w", "b") for i in range(3)}
            model = NeuralReference(fit_asof, pars, data["x_mean"], data["x_sd"],
                                    float(data["price_mean"]), float(data["price_sd"]), data["epoch_fit_nll"])
    with np.load(artifact("calibration.npz"), allow_pickle=False) as data:
        maps = tuple(PITMap(data[f"map_x_{i}"], data[f"map_y_{i}"],
                            tuple(data[f"endpoint_pile_{i}"])) for i in range(2))
        dates = tuple(map(date.fromisoformat, data["dates"]))
        cuts = data["offsets"][1:-1]
        cal = Calibration(name, cal_asof, maps, dates, tuple(np.split(data["keys"], cuts)),
                          tuple(np.split(data["pits"], cuts)))
    return model, cal, artifact


def compare_saved(path, scenario, neural):
    with np.load(path, allow_pickle=False) as saved:
        for k, x in (("keys", scenario.keys), ("donor_indices", scenario.donor_indices), ("paths", scenario.values)):
            if not np.array_equal(saved[k], x):
                raise ValueError(f"Frozen validation replay mismatch in {path.name} {k}")
        if not neural and not np.array_equal(saved["weights"], scenario.weights):
            raise ValueError("Frozen validation weights differ")


def record(f, bundle, split, verification):
    basis = basis_mwh(np.repeat(f.hourly_forecast_mw, 2))
    if not np.array_equal(basis, f.contract_basis_mwh):
        raise ValueError("Contract basis differs from v1.2")
    fixed = fixed_contracts(basis)
    day = str(f.day)
    decisions = {"date": day, "keys": f.keys.astype(int).tolist(), "basis": basis.tolist(),
                 "fixed": {k: v.tolist() for k, v in fixed.items()}, "models": {}, "fixed_var_loss": {}}
    paths_meta, frontiers = {"date": day, "models": {}}, {"date": day, "models": {}}
    sizes = len(f.keys)
    common = None
    for name, (model, calibration, banks, artifact) in bundle.items():
        bank = banks[sizes]
        margins = model.predict(f)
        sc = _couple(margins, calibration, bank, f.origin)
        donors = sc.donor_indices
        if common is not None and (bank.dates != common[0] or not np.array_equal(donors, common[1])):
            raise ValueError("Models used different donor starts/draws")
        common = bank.dates, donors
        if split == "validation":
            compare_saved(artifact(f"{day}.npz"), sc, name == "neural")
            verification[name]["validation_path_replays"] += 1
        quarter = (f.day.month - 1) // 3
        meta = {"paths_sha256": array_sha(sc.values, "<f8"), "shape": list(sc.values.shape),
                "weights_sha256": array_sha(sc.weights, "<f8"), "keys_sha256": array_sha(sc.keys, "<i8"),
                "donor_indices_sha256": array_sha(donors, "<i8"),
                "eligible_donor_dates_sha256": sha256(canonical_bytes([str(d) for d in bank.dates])),
                "eligible_donors": len(bank.dates), "drawn_donors": len(np.unique(donors)),
                "dst_fallback": bool(bank.fallback),
                "share_drawn_outside_origin_calendar_quarter": float(np.mean(
                    [((bank.dates[i].month - 1) // 3) != quarter for i in donors]))}
        paths_meta["models"][name] = meta
        decisions["models"][name], decisions["fixed_var_loss"][name], frontiers["models"][name] = {}, {}, {}
        for strike in STRIKES:
            k = str(strike)
            selected, frontier, mean, es, revenues = optimise(sc.values, sc.weights, basis, strike)
            decisions["models"][name][k] = selected
            fixed_var = {}
            for policy, vector in fixed.items():
                rev, _ = cashflows(sc.values[:, :, 0], sc.values[:, :, 1], vector, strike)
                fixed_var[policy] = float(risk(rev, sc.weights)[1][0])
            decisions["fixed_var_loss"][name][k] = fixed_var
            frontiers["models"][name][k] = {"mean_revenue": mean.tolist(), "es_loss": es.tolist(),
                                             "nondominated_hedge_pct": frontier.tolist()}
            if strike == 70:
                h = selected["0.25"]["hedge_pct"]
                meta["primary_worst_tail_donors"] = tail_donors(revenues[h], sc.weights, donors)
                if split == "validation":
                    other = _couple(margins, calibration, bank, f.origin, seed=1732)
                    alt = optimise(other.values, other.weights, basis, strike)[0]["0.25"]
                    delta = abs(h - alt["hedge_pct"])
                    verification[name]["alternate_seed_changed_days"] += int(delta != 0)
                    verification[name]["alternate_seed_total_abs_hedge_pct"] += delta
                    verification[name]["alternate_seed_max_abs_hedge_pct"] = max(
                        delta, verification[name]["alternate_seed_max_abs_hedge_pct"])
                    meta["validation_seed_1732_primary"] = {"hedge_pct": alt["hedge_pct"],
                                                           "utility": alt["utility"],
                                                           "paths_sha256": array_sha(other.values, "<f8")}
    return decisions, paths_meta, frontiers


def run(args, out):
    started = time.monotonic()
    permit = json.loads(verify(args.bundle / "permit.json", PARENT_PERMIT).read_bytes())
    hashes = permit["projection_sha256"]
    for role in ("fit", "calibration", "validation"):
        verify(args.bundle / (role + ".json"), hashes[role])
    train_rows = json.loads((args.bundle / "fit.json").read_bytes())
    if any(r["split"] != "fit" for r in train_rows) or [r["date"] for r in train_rows] != permit["eligible_days"]["fit"]:
        raise ValueError("Training threshold scope mismatch")
    training = np.concatenate([r["targets"] for r in train_rows])
    thresholds = {"generation_p10_mwh": float(np.quantile(training[:, 0], 0.1)),
                  "price_p90_gbp_per_mwh": float(np.quantile(training[:, 1], 0.9))}
    if args.split == "validation":
        if args.predictors is not None or args.predictors_sha256 is not None:
            raise ValueError("Validation uses the frozen validation projection")
        rows = [{k: r[k] for k in PREDICTORS} for r in json.loads((args.bundle / "validation.json").read_bytes())]
        input_sha = hashes["validation"]
    else:
        if args.predictors is None or not args.predictors_sha256:
            raise ValueError("Audited predictor projection and independent digest required")
        rows = json.loads(verify(args.predictors, args.predictors_sha256).read_bytes())
        input_sha = args.predictors_sha256
    dates = [r["date"] for r in rows]
    if dates != permit["eligible_days"][args.split] or dates != sorted(set(dates)) or not dates:
        raise ValueError("Eligible calendar differs from frozen v1.2 permit")
    predictors = [features(r) for r in rows]
    sizes = sorted({len(f.keys) for f in predictors})
    fit_asof, cal_asof = [cutoff(date.fromisoformat(permit["boundaries"][s][0])) for s in ("calibration", "validation")]
    bundle = {}
    for name, folder in (("windfor_residual", args.baseline), ("neural", args.neural)):
        model, cal, artifact = restore(name, folder, fit_asof, cal_asof)
        if [str(d) for d in cal.days] != permit["eligible_days"]["calibration"]:
            raise ValueError("Frozen donor dates differ from calibration block")
        bundle[name] = model, cal, {h: cal.windows(h) for h in sizes}, artifact
    verification = {name: {"validation_path_replays": 0, "alternate_seed_changed_days": 0,
                           "alternate_seed_total_abs_hedge_pct": 0, "alternate_seed_max_abs_hedge_pct": 0}
                    for name in bundle}
    filenames = ("decisions.jsonl", "scenarios.jsonl", "frontiers.jsonl")
    with ExitStack() as stack:
        files = [stack.enter_context((out / k).open("wb")) for k in filenames]
        for f in predictors:
            if _rss_gib() > 4 or time.monotonic() - started > 14400:
                raise RuntimeError("Phase 4 predictor resource budget exhausted")
            for handle, payload in zip(files, record(f, bundle, args.split, verification), strict=True):
                handle.write(canonical_bytes(payload) + b"\n")
    result = {"schema": "isobar.decision-freeze/1", "split": args.split, "eligible_days": len(dates),
              "eligible_slots": sum(len(f.keys) for f in predictors), "inputs_sha256": input_sha,
              "fit_thresholds": thresholds, "parent_permit_sha256": PARENT_PERMIT,
              "frozen_artifact_maps": MAP_SHA, "ordered_dates_sha256": sha256(canonical_bytes(dates)),
              "files_sha256": {k: file_sha(out / k) for k in filenames}, "verification": verification,
              "test_target_reads": 0, "fit_calls": 0,
              "resources": {"wall_seconds": time.monotonic() - started, "peak_rss_gib": _rss_gib()}}
    (out / "manifest.json").write_bytes(canonical_bytes(result) + b"\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("bundle", "baseline", "neural", "output"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--split", choices=("validation", "test"), required=True)
    parser.add_argument("--predictors", type=Path)
    parser.add_argument("--predictors-sha256")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Output freeze already exists")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        out = Path(temp) / "run"
        out.mkdir(mode=0o700)
        result = run(args, out)
        os.rename(out, args.output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
