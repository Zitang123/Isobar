"""Launch the registered v1.2 worker with the independent auditor's external permit pin.

PYTHONPATH=src python3 docs/january-qualification/run_baselines.py \
    --bundle PRIVATE_MODELLER_DIRECTORY --permit-sha256 REVIEWER_PIN \
    --output NEW_PRIVATE_OUTPUT_DIRECTORY

The worker emits an aggregate JSON report on stdout. Paths, fits, donor draws,
day-level diagnostics and the three signed input projections are private.
"""

import argparse
import hashlib
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# Set thread limits before importing numerical libraries.
# ruff: noqa: E402
for name in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[name] = "1"

import numpy as np

from isobar.diagnostics import COVERAGE, QUANTILES, _dependence
from isobar.freeze import canonical_bytes, sha256
from isobar.recovery_models import MODELS, SPLITS
from isobar.scenarios import rng_for
from isobar.signal_freeze import require_signal_permit
from isobar.signal_models import run_signal_validation


def checked_json(path, digest):
    body = path.read_bytes()
    if sha256(body) != digest:
        raise ValueError(f"Evidence digest differs for {path.name}")
    return json.loads(body)


def verify_marginal_arrays(paths, actual, quantiles, stored):
    """Independent score identities, including a CRPS pair-distance sum over adjacent gaps."""
    ranks = np.sort(paths, axis=0)
    n = len(ranks)
    left = np.arange(1, n)[:, None, None] / n
    crps = np.abs(paths - actual).mean(axis=0) - (
        np.diff(ranks, axis=0) * left * (1 - left)
    ).sum(axis=0)
    np.testing.assert_allclose(crps, stored["crps"], rtol=1e-10, atol=1e-10)
    delta = actual[:, :, None] - quantiles
    loss = np.maximum(QUANTILES * delta, (QUANTILES - 1) * delta)
    np.testing.assert_allclose(
        loss, stored["pinball_per_level"], rtol=1e-12, atol=1e-12
    )
    for level in COVERAGE:
        tail = (1 - level) / 2
        lo, hi = (
            np.flatnonzero(np.isclose(QUANTILES, p)).item() for p in (tail, 1 - tail)
        )
        covered = (quantiles[:, :, lo] <= actual) & (actual <= quantiles[:, :, hi])
        np.testing.assert_array_equal(covered, stored[f"coverage_{level:.2f}"])


def joint_day(paths, observed, scale, thresholds, pairs):
    """Dimension-normalised energy score and joint diagnostics on the selected UTC grid."""
    n = len(observed)
    normalizer = np.sqrt(2 * n)
    error = np.linalg.norm((paths - observed) / scale, axis=(1, 2)).mean()
    left, right = pairs
    distance = np.linalg.norm((paths[left] - paths[right]) / scale, axis=(1, 2)).mean()

    def events(x):
        return int(((x[..., 0] <= thresholds[0]) & (x[..., 1] >= thresholds[1])).sum())

    return {
        "energy_score": float((error - 0.5 * distance) / normalizer),
        "observed_events": events(observed),
        "observed_slots": n,
        "scenario_events": events(paths),
        "scenario_slots": len(paths) * n,
        "dependence": _dependence(paths, observed),
    }


def aggregate_joint(days):
    def mean(seq):
        return float(np.mean(seq)) if seq else None

    out = {"energy_score_equal_day_mean": mean([d["energy_score"] for d in days])}
    for stream in ("observed", "scenario"):
        events = sum(d[f"{stream}_events"] for d in days)
        count = sum(d[f"{stream}_slots"] for d in days)
        out[stream] = {"events": events, "slots": count, "frequency": events / count}
    out["dependence"] = {}
    for name in days[0]["dependence"]:
        defined = [
            d["dependence"][name]
            for d in days
            if all(d["dependence"][name][k] is not None for k in ("actual", "scenario"))
        ]
        out["dependence"][name] = {
            "defined_days_with_paired_estimates": len(defined),
            "observed": mean([d["actual"] for d in defined]),
            "scenario": mean([d["scenario"] for d in defined]),
        }
    return out


def replay_first_path(model, folder, record, training, bank):
    """Recover the first simulated trajectory by counting donor orderings, without the scenario builder."""
    day = date.fromisoformat(record["date"])
    horizon = len(record["delivery_utc"])
    starts = bank[str(horizon)]["eligible_starts"]
    with (
        np.load(folder / "fit.npz", allow_pickle=False) as fitted,
        np.load(folder / "calibration.npz", allow_pickle=False) as calibrated,
        np.load(folder / f"{day}.npz", allow_pickle=False) as saved,
    ):
        seed = rng_for(1731, day)
        draws = seed.integers(len(starts), size=1000)
        permutation = seed.permutation(1000)
        np.testing.assert_array_equal(draws, saved["donor_indices"])
        first_tie_position = np.flatnonzero(permutation == 0).item()
        first_of_day = dict(zip(calibrated["dates"], calibrated["offsets"][:-1]))
        starts_for_draws = np.array([first_of_day[starts[j]] for j in draws])
        pits = calibrated["pits"]
        centres = fitted["centres"]
        actual_path = saved["paths"][0]
        quantiles = saved["quantiles"]
        utc_local = ZoneInfo("Europe/London")
        weekend = int(day.weekday() >= 5)
        for i, timestamp in enumerate(record["delivery_utc"]):
            local = datetime.fromisoformat(timestamp).astimezone(utc_local)
            slot = 2 * local.hour + local.minute // 30
            for target in (0, 1):
                signal = model == "windfor_residual" and target == 0
                last = f"offset_{int(record['offset_minutes'][i])}" if signal else "all"
                for group in (f"cell_{weekend}_{slot}", f"slot_{slot}", last):
                    field = f"error_{target}_{group}"
                    if field in fitted and len(fitted[field]) >= 30:
                        break
                else:
                    raise ValueError("Missing donor marginal support")
                residual = fitted[field]
                if signal and i == 0:
                    direct = []
                    for row in training:
                        w = int(date.fromisoformat(row["date"]).weekday() >= 5)
                        for k, t in enumerate(row["delivery_utc"]):
                            fit_local = datetime.fromisoformat(t).astimezone(utc_local)
                            h = 2 * fit_local.hour + fit_local.minute // 30
                            if group in (
                                f"cell_{w}_{h}",
                                f"slot_{h}",
                                f"offset_{int(row['offset_minutes'][k])}",
                            ):
                                direct.append(
                                    row["targets"][k][0] - row["signal_mw"][k] / 400
                                )
                    np.testing.assert_array_equal(sorted(direct), residual)
                centre = (
                    record["signal_mw"][i] / 400
                    if signal
                    else centres[weekend * 48 + slot, target]
                )
                support = residual + centre
                if target == 0:
                    support = np.maximum(support, 0.0)
                cumulative = np.interp(
                    np.arange(1, len(support) + 1) / len(support),
                    calibrated[f"map_x_{target}"],
                    calibrated[f"map_y_{target}"],
                )
                sample = pits[starts_for_draws + i, target]
                rank = int((sample < sample[0]).sum()) + int(
                    (sample[permutation[:first_tie_position]] == sample[0]).sum()
                )
                atom = next(
                    j
                    for j, probability in enumerate(cumulative)
                    if probability >= (rank + 0.5) / 1000
                )
                np.testing.assert_equal(actual_path[i, target], support[atom])
                if signal and i == 0:
                    recovered = [
                        support[next(j for j, p in enumerate(cumulative) if p >= q)]
                        for q in QUANTILES
                    ]
                    np.testing.assert_array_equal(quantiles[i, target], recovered)


def sensitivity_intervals(scores, bounds):
    """Registered moving-block lengths, paired over the same scheduled calendar and retained gaps."""
    start, end = map(date.fromisoformat, bounds)
    dates = [
        (start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)
    ]
    offsets = scores["offsets_by_date"]
    summaries = {}
    for block in (3, 7, 14):
        n = len(dates)
        starts = rng_for(1733, "validation").integers(
            n - block + 1, size=(2000, (n + block - 1) // block)
        )
        selected = (starts[:, :, None] + np.arange(block)).reshape(2000, -1)[:, :n]
        result = {}
        for group in ("combined", "offset_0", "offset_30"):
            result[group] = {}
            for var in ("G", "P"):
                result[group][var] = {}
                for metric in ("pinball", "crps"):
                    values = np.array(
                        [
                            offsets["windfor_residual"][d][group][var][metric]
                            - offsets["seasonal"][d][group][var][metric]
                            if d in offsets["seasonal"]
                            else np.nan
                            for d in dates
                        ]
                    )
                    sampled = values[selected]
                    n_obs = np.isfinite(sampled).sum(axis=1)
                    valid = n_obs > 0
                    means = np.nansum(sampled[valid], axis=1) / n_obs[valid]
                    result[group][var][metric] = {
                        "mean": float(np.nanmean(values)),
                        "defined_replicates": int(valid.sum()),
                        "percentile_95": np.quantile(means, [0.025, 0.975]).tolist(),
                    }
        summaries[str(block)] = result
    return summaries


def summarise(folder, inputs, permit, manifest):
    hashes = manifest["files_sha256"]
    scores = checked_json(folder / "validation.json", hashes["validation.json"])
    training = checked_json(inputs["fit"], permit["projection_sha256"]["fit"])
    validation = checked_json(
        inputs["validation"], permit["projection_sha256"]["validation"]
    )
    y_fit = np.concatenate([np.asarray(d["targets"]) for d in training])
    scales = np.array([50.0, max(float(y_fit[:, 1].std()), 1e-6)])
    thresholds = np.array(
        [np.quantile(y_fit[:, 0], 0.1), np.quantile(y_fit[:, 1], 0.9)]
    )
    metrics = scores["offsets_equal_day_summary"]
    groups = ("combined", "offset_0", "offset_30")
    diagnostics = {}
    alternate_seed = {}
    donors = {}
    replayed_slots = 0

    for model in MODELS:
        grouped = {k: [] for k in groups}
        banks = checked_json(
            folder / model / "donors.json", hashes[f"{model}/donors.json"]
        )
        donors[model] = {
            h: {
                "distinct_eligible_starts": len(set(bank["eligible_starts"])),
                "contiguous_utc_fallback": bank["dst_fallback"],
            }
            for h, bank in banks.items()
        }
        replay_first_path(model, folder / model, validation[0], training, banks)
        for record in validation:
            d = record["date"]
            actual = np.asarray(record["targets"])
            infile = f"{model}/{d}.npz"
            with (folder / infile).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != hashes[infile]:
                    raise ValueError("Scenario artifact digest mismatch")
                stream.seek(0)
                with np.load(stream, allow_pickle=False) as saved:
                    paths = saved["paths"]
                    offsets = np.asarray(record["offset_minutes"])
                    if paths.shape != (1000, len(actual), 2):
                        raise ValueError("Invalid number of scenario paths")
                    np.testing.assert_array_equal(saved["offset_minutes"], offsets)
                    np.testing.assert_array_equal(saved["levels"], QUANTILES)
                    np.testing.assert_allclose(
                        saved["weights"], 1 / 1000, rtol=0, atol=1e-15
                    )
                    verify_marginal_arrays(paths, actual, saved["quantiles"], saved)
            replayed_slots += len(actual)
            indices = rng_for(1734, date.fromisoformat(d)).integers(1000, size=(2, 512))
            for name, mask in zip(
                groups, (np.ones(len(actual), bool), offsets == 0, offsets == 30)
            ):
                row = joint_day(
                    paths[:, mask], actual[mask], scales, thresholds, indices
                )
                grouped[name].append(row)
            baseline = scores["daily"][model][d]["multivariate"]
            np.testing.assert_allclose(
                grouped["combined"][-1]["energy_score"],
                baseline["joint_energy_score"],
                rtol=1e-12,
                atol=1e-12,
            )
            if (
                grouped["combined"][-1]["observed_events"]
                != baseline["actual_low_wind_high_price_count"]
            ):
                raise ValueError("Joint observed event count differs")
            if (
                grouped["combined"][-1]["scenario_events"]
                != baseline["scenario_low_wind_high_price_count"]
            ):
                raise ValueError("Joint scenario event count differs")
        diagnostics[model] = {g: aggregate_joint(grouped[g]) for g in groups}
        alternate = [
            row["sensitivity_seed_1732"] for row in scores["daily"][model].values()
        ]
        alternate_events = sum(row["coexceedance_count"] for row in alternate)
        alternate_periods = sum(row["periods"] for row in alternate)
        alternate_seed[model] = {
            "events": alternate_events,
            "scenario_slots": alternate_periods,
            "frequency": alternate_events / alternate_periods,
        }
        for group in groups:
            values = [
                score[group] for score in scores["offsets_by_date"][model].values()
            ]
            for var in ("G", "P"):
                metrics[model][group][var]["mean_pinball_by_quantile"] = np.mean(
                    [v[var]["pinball_by_level"] for v in values], axis=0
                ).tolist()

    return {
        "study": manifest["scope"],
        "units": scores["units"],
        "protocol_sha256": permit["protocol_sha256"],
        "permit_sha256": manifest["parent_sha256"],
        "projection_sha256": permit["projection_sha256"],
        "pinned_private_artifact_digest_map_sha256": sha256(canonical_bytes(hashes)),
        "private_validation_json_sha256": hashes["validation.json"],
        "pinball_quantiles": QUANTILES.tolist(),
        "counts": {s: len(manifest["dates"][s]) for s in SPLITS},
        "validation_slots": manifest["validation_periods"],
        "scenario_paths_per_day_per_model": 1000,
        "score_recheck_model_slots": replayed_slots,
        "independently_reconstructed_first_trajectories": len(MODELS),
        "first_signal_marginal_quantiles_reconstructed": len(QUANTILES),
        "validation_metrics_equal_day": metrics,
        "paired_comparisons": scores["paired_baselines"],
        "paired_windfor_minus_seasonal_by_calendar_block_length": sensitivity_intervals(
            scores, permit["boundaries"]["validation"]
        ),
        "alternative_seed_1732_joint_tail": alternate_seed,
        "joint_diagnostics": diagnostics,
        "dependence_lag_minutes_per_step": {
            "combined": 30,
            "offset_0": 60,
            "offset_30": 60,
        },
        "donors_by_horizon": donors,
        "test_days_scored": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", required=True, type=Path)
    p.add_argument("--permit-sha256", required=True)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    os.umask(0o077)
    permit = json.loads((args.bundle / "permit.json").read_bytes())
    require_signal_permit(permit, trusted_freeze_sha256=args.permit_sha256)
    inputs = {s: args.bundle / f"{s}.json" for s in SPLITS}
    result = run_signal_validation(
        projection_paths=inputs,
        permit=permit,
        trusted_permit_sha256=args.permit_sha256,
        output_dir=args.output,
    )
    report = summarise(args.output, inputs, permit, result)
    print(json.dumps(report, sort_keys=True, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
