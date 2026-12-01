"""Private Phase 2 validation runner. No final-test reader or policy optimiser."""

from __future__ import annotations

import hashlib
import json
import os
import resource
import sys
import tempfile
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from scipy.stats import rankdata

from .calendar import cutoff
from .freeze import require_fit_permit
from .references import MODELS, ReferenceDay, check_block, fit_references, utc
from .scenarios import Calibration, couple, randomized_pits, rng_for

QUANTILES = np.array([0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95])
COVERAGE = (0.50, 0.80, 0.90)


def empirical_crps(values, actual):
    """CRPS of an equally weighted ensemble; target axes follow the draw axis."""
    ranked = np.sort(values, axis=0)
    n = len(ranked)
    factors = (2 * np.arange(1, n + 1) - n - 1).reshape((n,) + (1,) * (ranked.ndim - 1))
    return np.mean(np.abs(ranked - actual), axis=0) - np.sum(
        factors * ranked, axis=0
    ) / (n * n)


def _paired_corr(a, b, spearman=False):
    if spearman:
        a, b = rankdata(a, axis=-1), rankdata(b, axis=-1)
    a = a - a.mean(axis=-1, keepdims=True)
    b = b - b.mean(axis=-1, keepdims=True)
    denom = np.sqrt(np.sum(a * a, axis=-1) * np.sum(b * b, axis=-1))
    return np.divide(
        np.sum(a * b, axis=-1),
        denom,
        where=denom > 0,
        out=np.full_like(denom, np.nan, dtype=float),
    )


def _dependence(paths, actual):
    result = {}
    full = np.concatenate((paths, actual[None, :, :]))

    def record(key, a, b, spearman=False):
        corr = _paired_corr(a, b, spearman)
        valid = np.isfinite(corr[:-1])
        result[key] = {
            "actual": float(corr[-1]) if np.isfinite(corr[-1]) else None,
            "scenario": float(corr[:-1][valid].mean()) if valid.any() else None,
            "defined_paths": int(valid.sum()),
        }

    for t, variable in enumerate(("G", "P")):
        for lag in (1, 4):
            record(f"{variable}_acf_{lag}", full[:, :-lag, t], full[:, lag:, t])
    record("G_P_spearman_lag0", full[:, :, 0], full[:, :, 1], True)
    record("G_P_spearman_plus1", full[:, :-1, 0], full[:, 1:, 1], True)
    record("G_P_spearman_minus1", full[:, 1:, 0], full[:, :-1, 1], True)
    return result


def _quantiles(margins, maps, levels):
    return np.array(
        [[slot[t].quantile(levels, maps[t]) for t in (0, 1)] for slot in margins.slots]
    )


def score_day(margins, calibration, scenarios, observed, price_sd, tail_thresholds):
    """Observe validation labels only after features-only prediction and coupling."""
    if observed.split != "validation" or margins.day != observed.day:
        raise ValueError("validation-only scoring or date mismatch")
    if not np.array_equal(margins.keys, observed.features.keys) or not np.array_equal(
        scenarios.keys, margins.keys
    ):
        raise ValueError("unaligned validation keys")
    if scenarios.values.shape != (1000, len(margins.keys), 2):
        raise ValueError("wrong scenario dimensions")
    if scenarios.weights.shape != (1000,) or not np.allclose(
        scenarios.weights, 0.001, rtol=0, atol=1e-15
    ):
        raise ValueError("reference diagnostics require 1000 equally weighted paths")
    y, paths = observed.targets, scenarios.values
    q = _quantiles(margins, calibration.maps, QUANTILES)
    error = y[:, :, None] - q
    pb = error * (QUANTILES - (error < 0))
    crps = empirical_crps(paths, y)
    calibrated_pit = randomized_pits(margins, y, calibration.maps)
    raw_pit = randomized_pits(margins, y)
    metrics = {}
    fine = {"pinball": pb.mean(axis=2), "crps": crps, "mae": np.abs(error[:, :, 3])}
    for nominal in COVERAGE:
        lo, hi = {0.5: (2, 4), 0.8: (1, 5), 0.9: (0, 6)}[nominal]
        fine[f"coverage_{nominal:.2f}"] = (q[:, :, lo] <= y) & (y <= q[:, :, hi])
        fine[f"width_{nominal:.2f}"] = q[:, :, hi] - q[:, :, lo]
    for t, name in enumerate(("G", "P")):
        metrics[name] = {key: float(val[:, t].mean()) for key, val in fine.items()}
        metrics[name]["pinball_per_quantile"] = pb[:, t, :].mean(axis=0).tolist()
        metrics[name]["pit_bins_raw"] = np.histogram(
            raw_pit[:, t], bins=10, range=(0, 1)
        )[0].tolist()
        metrics[name]["pit_bins_calibrated"] = np.histogram(
            calibrated_pit[:, t], bins=10, range=(0, 1)
        )[0].tolist()
        metrics[name]["actual_min_max"] = [float(y[:, t].min()), float(y[:, t].max())]
        metrics[name]["mean_path_min_max"] = [
            float(paths[:, :, t].min(axis=1).mean()),
            float(paths[:, :, t].max(axis=1).mean()),
        ]
        metrics[name]["actual_max_abs_ramp"] = float(np.max(np.abs(np.diff(y[:, t]))))
        metrics[name]["mean_path_max_abs_ramp"] = float(
            np.max(np.abs(np.diff(paths[:, :, t], axis=1)), axis=1).mean()
        )
    scale = np.array([50.0, max(float(price_sd), 1e-6)])
    norm = np.sqrt(2 * len(y))
    first = np.linalg.norm((paths - y) / scale, axis=(1, 2)).mean() / norm
    g = rng_for(1734, observed.day)
    ix, jx = g.integers(len(paths), size=(2, 512))
    second = np.linalg.norm((paths[ix] - paths[jx]) / scale, axis=(1, 2)).mean() / norm
    g10, p90 = tail_thresholds
    actual_event = (y[:, 0] <= g10) & (y[:, 1] >= p90)
    path_event = (paths[:, :, 0] <= g10) & (paths[:, :, 1] >= p90)
    metrics["multivariate"] = {
        "joint_energy_score": float(first - 0.5 * second),
        "actual_low_wind_high_price_count": int(actual_event.sum()),
        "actual_periods": len(y),
        "scenario_low_wind_high_price_count": int(path_event.sum()),
        "scenario_periods": path_event.size,
        "dependence": _dependence(paths, y),
    }
    arrays = {
        "quantiles": q,
        "levels": QUANTILES,
        "pit_raw": raw_pit,
        "pit": calibrated_pit,
        "pinball_per_level": pb,
        **fine,
    }
    return metrics, arrays


def _summary(daily, calendar_days):
    """Equal-day means and paired moving blocks on a calendar with gaps retained."""
    date_index = {day.isoformat(): i for i, day in enumerate(calendar_days)}
    n = len(calendar_days)
    if n < 7:
        raise ValueError("validation calendar too short for prespecified blocks")
    rng = rng_for(1733, "validation")
    starts = rng.integers(n - 7 + 1, size=(2000, (n + 6) // 7))
    boot = (starts[:, :, None] + np.arange(7)).reshape(2000, -1)[:, :n]
    result = {}
    daily_vectors = {}
    for name, rows in daily.items():
        result[name] = {}
        for t in ("G", "P"):
            record = {}
            for metric in (
                "pinball",
                "crps",
                "mae",
                "coverage_0.50",
                "coverage_0.80",
                "coverage_0.90",
                "width_0.50",
                "width_0.80",
                "width_0.90",
            ):
                xs = np.full(n, np.nan)
                for day, measured in rows.items():
                    xs[date_index[day]] = measured[t][metric]
                daily_vectors[(name, t, metric)] = xs
                vals = np.nanmean(xs[boot], axis=1)
                vals = vals[np.isfinite(vals)]
                record[metric] = {
                    "estimate": float(np.nanmean(xs)),
                    "paired_calendar_block_95": np.quantile(
                        vals, [0.025, 0.975]
                    ).tolist(),
                }
            record["coverage_90_warning"] = (
                abs(record["coverage_0.90"]["estimate"] - 0.9) > 0.05
            )
            result[name][t] = record
    diffs = {}
    joint_intervals = {}
    for model, outputs in daily.items():
        groups = {}
        for d, values in outputs.items():
            joint = values["multivariate"]
            values_by_day = {
                "energy_score": joint["joint_energy_score"],
                "low_wind_high_price_probability_error": (
                    joint["scenario_low_wind_high_price_count"]
                    / joint["scenario_periods"]
                    - joint["actual_low_wind_high_price_count"]
                    / joint["actual_periods"]
                ),
            }
            for name, corr in joint["dependence"].items():
                if corr["scenario"] is not None and corr["actual"] is not None:
                    values_by_day[name + "_scenario_minus_actual"] = (
                        corr["scenario"] - corr["actual"]
                    )
            for name, value in values_by_day.items():
                groups.setdefault(name, np.full(n, np.nan))[date_index[d]] = value
        joint_intervals[model] = {}
        for name, vector in groups.items():
            estimates = np.nanmean(vector[boot], axis=1)
            joint_intervals[model][name] = {
                "days_defined": int(np.isfinite(vector).sum()),
                "estimate": float(np.nanmean(vector)),
                "paired_calendar_block_95": np.nanquantile(
                    estimates, [0.025, 0.975]
                ).tolist(),
            }
    for model in ("persistence", "seasonal"):
        diffs[model + "_minus_official_residual"] = {}
        for t in ("G", "P"):
            diffs[model + "_minus_official_residual"][t] = {}
            for metric in ("pinball", "crps"):
                diff = (
                    daily_vectors[(model, t, metric)]
                    - daily_vectors[("official_residual", t, metric)]
                )
                vals = np.nanmean(diff[boot], axis=1)
                diffs[model + "_minus_official_residual"][t][metric] = {
                    "estimate": float(np.nanmean(diff)),
                    "paired_calendar_block_95": np.nanquantile(
                        vals, [0.025, 0.975]
                    ).tolist(),
                }
    return {
        "models": result,
        "paired_differences": diffs,
        "joint_diagnostics": joint_intervals,
    }


def _stratify(store, observed, scores, start):
    # Each stratum has one summary per eligible day. Equal-day aggregation
    # avoids giving the autumn clock change extra weight.
    h = len(observed.targets)
    day = observed.day
    all_slots = np.ones(h, dtype=bool)
    masks = {
        f"calendar_quarter_{day.year}_Q{1 + (day.month - 1) // 3}": all_slots,
        f"validation_30_day_block_{1 + (day - start).days // 30}": all_slots,
        f"day_length_{h}": all_slots,
        "negative_price": observed.targets[:, 1] < 0,
        "nonnegative_price": observed.targets[:, 1] >= 0,
    }
    leads = (observed.features.keys - observed.features.origin.timestamp()) / 1800
    names = [
        "pinball",
        "crps",
        "coverage_0.50",
        "coverage_0.80",
        "coverage_0.90",
        "width_0.50",
        "width_0.80",
        "width_0.90",
    ]
    matrix = np.stack([scores[key] for key in names], axis=1)  # [period,metric,target]

    def accumulate(name, count, mean):
        state = store.setdefault(name, {"dates": [], "n_periods": 0, "means": []})
        state["dates"].append(day)
        state["n_periods"] += count
        state["means"].append(mean)

    for key, mask in masks.items():
        if mask.any():
            accumulate(key, int(mask.sum()), matrix[mask].mean(axis=0))
    for i, lead in enumerate(leads):
        accumulate(f"half_hours_from_cutoff_{int(lead)}", 1, matrix[i])


def _stratified_intervals(store, dates):
    n = len(dates)
    index = {d: i for i, d in enumerate(dates)}
    g = rng_for(1733, "validation")
    starts = g.integers(n - 7 + 1, size=(2000, (n + 6) // 7))
    sampled = (starts[:, :, None] + np.arange(7)).reshape(2000, -1)[:, :n]
    counts = np.zeros((2000, n), dtype=float)
    np.add.at(counts, (np.arange(2000)[:, None], sampled), 1)
    output = {}
    for group, state in store.items():
        means = np.stack(state["means"])
        weights = counts[:, [index[d] for d in state["dates"]]]
        totals = weights.sum(axis=1)
        valid = totals > 0
        resampled = weights[valid] @ means.reshape(len(means), -1) / totals[valid, None]
        bounds = np.quantile(resampled, [0.025, 0.975], axis=0).reshape(
            (2,) + means.shape[1:]
        )
        output[group] = {
            "n_days": len(means),
            "n_periods": state["n_periods"],
            "sparse": len(means) < 30,
            "estimate": means.mean(axis=0).tolist(),
            "paired_calendar_block_95": bounds.tolist(),
            "replicates_defined": int(valid.sum()),
        }
    return {
        "target_order": ["G", "P"],
        "metric_order": [
            "pinball",
            "crps",
            "coverage_0.50",
            "coverage_0.80",
            "coverage_0.90",
            "width_0.50",
            "width_0.80",
            "width_0.90",
        ],
        "groups": output,
    }


def _sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _rss_gib():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024**3 if sys.platform == "darwin" else 1024**2)


def run_validation(
    fit_days,
    calibration_days,
    validation_days,
    *,
    fit_asof_utc,
    calibration_asof_utc,
    output_dir,
    scope,
    freeze_id,
    expected_validation_dates,
    validation_start=None,
    approved_freeze=None,
):
    """Caller supplies the independently verified freeze and its eligible day sequence.

    Accepts ReferenceDay objects or their JSON mappings. Outputs are private and
    published atomically by directory rename. No input paths or holdout readers.
    """
    if scope not in ("synthetic_fixture", "qualified_historical_validation"):
        raise ValueError("unknown evidence class")
    if (
        not isinstance(freeze_id, str)
        or len(freeze_id) != 64
        or any(s not in "0123456789abcdef" for s in freeze_id)
    ):
        raise ValueError("missing freeze or fixture manifest digest")
    if scope == "qualified_historical_validation":
        if approved_freeze is None:
            raise ValueError(
                "qualified historical validation requires the independently approved fit permit"
            )
        require_fit_permit(approved_freeze, trusted_freeze_sha256=freeze_id)
        bounds = approved_freeze["freeze_before_fit"][
            "actual_fit_guard_calibration_validation_test_ranges"
        ]
        if str(validation_start) != bounds["validation"][0]:
            raise ValueError("validation start differs from approved freeze")
        if utc(fit_asof_utc) != cutoff(
            date.fromisoformat(bounds["calibration"][0])
        ) or utc(calibration_asof_utc) != cutoff(
            date.fromisoformat(bounds["validation"][0])
        ):
            raise ValueError(
                "historical fit/calibration cutoffs differ from approved freeze"
            )

    def convert(rows):
        return [
            r if isinstance(r, ReferenceDay) else ReferenceDay.from_mapping(r)
            for r in rows
        ]

    fit_days, calibration_days, validation_days = map(
        convert, (fit_days, calibration_days, validation_days)
    )
    if scope == "qualified_historical_validation":
        for part, rows in (
            ("fit", fit_days),
            ("calibration", calibration_days),
            ("validation", validation_days),
        ):
            if any(
                not (bounds[part][0] <= r.day.isoformat() <= bounds[part][1])
                for r in rows
            ):
                raise ValueError("projection contains rows outside its approved block")
    check_block(fit_days, "fit", fit_asof_utc)
    check_block(calibration_days, "calibration", calibration_asof_utc)
    check_block(validation_days, "validation")
    if not (
        fit_days[-1].day
        < calibration_days[0].day
        <= calibration_days[-1].day
        < validation_days[0].day
    ):
        raise ValueError("overlapping fit/calibration/validation blocks")
    if (
        utc(fit_asof_utc) > calibration_days[0].features.origin
        or utc(calibration_asof_utc) > validation_days[0].features.origin
    ):
        raise ValueError("frozen artefact created after forecast origin")
    if [d.day.isoformat() for d in validation_days] != [
        str(d) for d in expected_validation_dates
    ]:
        raise ValueError("common eligibility calendar mismatch")
    start = (
        date.fromisoformat(str(validation_start))
        if validation_start
        else validation_days[0].day
    )
    if scope == "qualified_historical_validation" and not validation_start:
        raise ValueError("frozen validation start required for historical evidence")
    length = (
        90
        if scope == "qualified_historical_validation"
        else (validation_days[-1].day - start).days + 1
    )
    dates = [start + timedelta(days=i) for i in range(length)]
    date_set = set(dates)
    if any(day.day not in date_set for day in validation_days):
        raise ValueError("validation input outside frozen 90-day interval")
    if scope == "qualified_historical_validation" and len(validation_days) < 86:
        raise ValueError("eligible validation days violate frozen 95% minimum")
    dest = Path(output_dir)
    if dest.exists():
        raise FileExistsError("preserve immutable validation output: " + str(dest))
    dest.parent.mkdir(parents=True, exist_ok=True)
    start_clock = time.monotonic()
    models = fit_references(fit_days, fit_asof_utc)
    fit_secs = time.monotonic() - start_clock
    if fit_secs > 3600 or _rss_gib() > 4:
        raise ValueError("fit exceeded approved resource budget")
    calibrations = {
        m: Calibration.fit(models[m], calibration_days, calibration_asof_utc)
        for m in MODELS
    }
    banks = {m: {h: calibrations[m].windows(h) for h in (46, 48, 50)} for m in MODELS}
    for h in (46, 48, 50):
        if len({banks[m][h].dates for m in MODELS}) != 1:
            raise ValueError("donor starts disagree across methods")
    fit_values = np.concatenate([d.targets for d in fit_days])
    psd = float(fit_values[:, 1].std())
    thresholds = (
        float(np.quantile(fit_values[:, 0], 0.1)),
        float(np.quantile(fit_values[:, 1], 0.9)),
    )
    daily = {m: {} for m in MODELS}
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".reference-") as tmp:
        out = Path(tmp) / "result"
        out.mkdir()
        for m in MODELS:
            strata = {}
            modeldir = out / m
            modeldir.mkdir()
            np.savez_compressed(modeldir / "fit.npz", **models[m].artifact_arrays())
            np.savez_compressed(
                modeldir / "calibration.npz", **calibrations[m].artifact_arrays()
            )
            for h, bank in banks[m].items():
                (modeldir / f"donors-{h}.json").write_text(
                    json.dumps(
                        {
                            "dates": [str(day) for day in bank.dates],
                            "dst_fallback": bank.fallback,
                        },
                        separators=(",", ":"),
                    )
                )
            for d in validation_days:
                if time.monotonic() - start_clock > 4 * 3600 or _rss_gib() > 4:
                    raise ValueError("validation exceeded approved resource budget")
                margins = models[m].predict(d.features)
                bank = banks[m][len(margins.keys)]
                scenario = couple(margins, calibrations[m], bank, d.features.origin)
                stats, scores = score_day(
                    margins, calibrations[m], scenario, d, psd, thresholds
                )
                alternate = couple(
                    margins, calibrations[m], bank, d.features.origin, seed=1732
                )
                exceed = (alternate.values[:, :, 0] <= thresholds[0]) & (
                    alternate.values[:, :, 1] >= thresholds[1]
                )
                stats["secondary_seed"] = {
                    "id": 1732,
                    "unique_donors": int(len(np.unique(alternate.donor_indices))),
                    "scenario_low_wind_high_price_count": int(exceed.sum()),
                    "scenario_periods": exceed.size,
                }
                _stratify(strata, d, scores, start)
                stats["unique_drawn_donors"] = int(
                    len(np.unique(scenario.donor_indices))
                )
                stats["pool_levels"] = dict(
                    Counter(
                        k.split("_")[0] for pair in margins.pool_levels for k in pair
                    )
                )
                daily[m][str(d.day)] = stats
                np.savez_compressed(
                    modeldir / f"{d.day}.npz",
                    keys=scenario.keys,
                    paths=scenario.values,
                    weights=scenario.weights,
                    donor_indices=scenario.donor_indices,
                    **scores,
                )
            (modeldir / "strata.json").write_text(
                json.dumps(_stratified_intervals(strata, dates), allow_nan=False)
            )
        summary = _summary(daily, dates)
        (out / "scores.json").write_text(
            json.dumps({"daily": daily, "summary": summary}, allow_nan=False)
        )
        hashes = {
            str(p.relative_to(out)): _sha(p)
            for p in sorted(out.rglob("*"))
            if p.is_file()
        }
        manifest = {
            "schema": "isobar.reference-validation/1",
            "scope": scope,
            "freeze_id": freeze_id,
            "fit_asof": utc(fit_asof_utc).isoformat(),
            "calibration_asof": utc(calibration_asof_utc).isoformat(),
            "model_ids": list(MODELS),
            "array_units": ["MWh", "GBP/MWh"],
            "numpy": np.__version__,
            "fit_days": len(fit_days),
            "calibration_days": len(calibration_days),
            "validation_days": len(validation_days),
            "validation_calendar_days": len(dates),
            "validation_periods": sum(len(d.features.keys) for d in validation_days),
            "fit_seconds": fit_secs,
            "wall_seconds": time.monotonic() - start_clock,
            "peak_rss_gib": _rss_gib(),
            "fit_price_sd": psd,
            "fit_g10_p90": thresholds,
            "files_sha256": hashes,
        }
        (out / "manifest.json").write_text(
            json.dumps(manifest, indent=2, allow_nan=False)
        )
        os.rename(out, dest)
    return manifest
