"""Study v1.2. A native hour-start WINDFOR value is a predictor at offsets 0 and 30."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from .calendar import cutoff
from .diagnostics import _rss_gib, _stratified_intervals, _stratify, score_day
from .recovery_models import (
    MODELS,
    SPLITS,
    SignalDay,
    SnapshotDay,
    SnapshotReference,
    _confidence,
    _couple,
    _fit,
)
from .references import (
    MIN_POOL,
    Marginal,
    MarginalDay,
    check_block,
    instants,
    readonly,
    time_matrix,
    utc,
)
from .scenarios import Calibration, rng_for

ROW_FIELDS = {
    "date",
    "split",
    "delivery_utc",
    "native_start_utc",
    "offset_minutes",
    "signal_mw",
    "publish_utc",
    "signal_version",
    "targets",
    "target_version_utc",
}


@dataclass(frozen=True)
class HourStartFeatures(SignalDay):
    """One immutable decision-time signal observation at each exact native UTC key."""

    native_start: np.ndarray
    offsets: np.ndarray
    versions: tuple

    def __post_init__(self):
        super().__post_init__()
        n = len(self.keys)
        object.__setattr__(self, "native_start", readonly(self.native_start, (n,)))
        object.__setattr__(self, "offsets", readonly(self.offsets, (n,)))
        object.__setattr__(self, "versions", tuple(self.versions))
        if (
            not np.array_equal(self.native_start, np.floor(self.keys / 3600) * 3600)
            or not np.array_equal(self.offsets, (self.keys - self.native_start) / 60)
            or set(self.offsets) != {0, 30}
        ):
            raise ValueError("native UTC floor-hour and explicit 0/30 offset mismatch")
        if len(self.versions) != n or any(
            not isinstance(v, str) or not v.strip() for v in self.versions
        ):
            raise ValueError("missing selected WINDFOR version identity")
        if self.versions[::2] != self.versions[1::2]:
            raise ValueError("native version differs for identical hour-start key")


class OffsetSnapshotDay(SnapshotDay):
    @classmethod
    def from_mapping(cls, row):
        if (
            not isinstance(row, dict)
            or set(row) != ROW_FIELDS
            or row["split"] not in SPLITS
        ):
            raise ValueError("unexpected v1.2 fields or forbidden split")
        keys = instants(row["delivery_utc"])
        n = len(keys)
        native = instants(row["native_start_utc"])
        mw = readonly(row["signal_mw"], (n,))
        published = readonly(instants(row["publish_utc"]), (n,))
        if not np.array_equal(mw[::2], mw[1::2]) or not np.array_equal(
            published[::2], published[1::2]
        ):
            raise ValueError(
                "two offsets reference different values or releases of the same native signal"
            )
        features = HourStartFeatures(
            date.fromisoformat(row["date"]),
            keys,
            native[::2],
            mw[::2],
            published[::2],
            native,
            row["offset_minutes"],
            row["signal_version"],
        )
        return cls(
            features,
            row["split"],
            row["targets"],
            time_matrix(row["target_version_utc"]),
        )


class OffsetResidual(SnapshotReference):
    def predict(self, features):
        if (
            not isinstance(features, HourStartFeatures)
            or features.origin < self.fit_asof
        ):
            raise ValueError("v1.2 native-lineage features and pre-origin fit required")
        # Keep the existing seasonal-price marginal; use an offset-specific G pool.
        previous = super().predict(features)
        slots, levels = [], []
        for i, ((day_type, half_hour), offset, signal) in enumerate(
            zip(features.cells(), features.offsets, features.wind_mwh)
        ):
            for group in (
                f"cell_{day_type}_{half_hour}",
                f"slot_{half_hour}",
                f"offset_{int(offset)}",
            ):
                sample = self.errors[0].get(group, ())
                if len(sample) >= MIN_POOL:
                    break
            else:
                raise ValueError(
                    "fewer than 30 fit errors in every same-offset residual pool"
                )
            g = Marginal(np.maximum(0.0, signal + sample))
            slots.append((g, previous.slots[i][1]))
            levels.append((group, previous.pool_levels[i][1]))
        return MarginalDay(
            features.day, features.keys, self.name, tuple(slots), tuple(levels)
        )


def fit_offset_models(fit_days, asof):
    if not fit_days or any(
        not isinstance(d.features, HourStartFeatures) for d in fit_days
    ):
        raise ValueError("v1.2 fitting requires explicit native keys and offsets")
    models = _fit(fit_days, asof)
    ref = models["windfor_residual"]
    errors = dict(ref.errors[0])
    for minute in (0, 30):
        group = np.concatenate(
            [
                (d.targets[:, 0] - d.features.wind_mwh)[d.features.offsets == minute]
                for d in fit_days
            ]
        )
        if len(group) < MIN_POOL:
            raise ValueError("insufficient training-only same-offset residuals")
        errors[f"offset_{minute}"] = np.sort(group)
    models["windfor_residual"] = OffsetResidual(
        ref.name, ref.fit_asof, ref.centres, (errors, ref.errors[1])
    )
    return models


SCORE_NAMES = (
    "pinball",
    "crps",
    "coverage_0.50",
    "coverage_0.80",
    "coverage_0.90",
    "width_0.50",
    "width_0.80",
    "width_0.90",
)


def score_offsets(day, scenarios, score_arrays):
    """Signed bias = ensemble mean minus observed value (native signal reported independently)."""
    if day.split != "validation" or not np.array_equal(
        day.features.keys, scenarios.keys
    ):
        raise ValueError("unaligned or non-validation offset score")
    weights = scenarios.weights
    pred = np.average(scenarios.values, axis=0, weights=weights)
    out = {}
    for label, mask in (
        ("combined", np.ones(len(day.targets), dtype=bool)),
        ("offset_0", day.features.offsets == 0),
        ("offset_30", day.features.offsets == 30),
    ):
        raw = day.features.wind_mwh[mask] - day.targets[mask, 0]
        content = {"periods": int(mask.sum()), "raw_signal_bias_mwh": float(raw.mean())}
        for t, var in enumerate(("G", "P")):
            metrics = {
                metric: float(score_arrays[metric][mask, t].mean())
                for metric in SCORE_NAMES
            }
            metrics["distribution_mean_bias"] = float(
                (pred[mask, t] - day.targets[mask, t]).mean()
            )
            metrics["pinball_by_level"] = (
                score_arrays["pinball_per_level"][mask, t, :].mean(axis=0).tolist()
            )
            metrics["calibrated_pit_bins"] = np.histogram(
                score_arrays["pit"][mask, t], bins=10, range=(0, 1)
            )[0].tolist()
            content[var] = metrics
        out[label] = content
    return out


def summarise_offsets(daily, dates):
    """Report paired 7-calendar-day intervals, with both offsets scored on identical dates."""
    day_index = {str(d): i for i, d in enumerate(dates)}
    keys = list(daily)
    if not keys or any(k not in day_index for k in keys):
        raise ValueError("offset score day outside frozen calendar")
    n = len(dates)
    rng = rng_for(1733, "validation")
    starts = rng.integers(n - 6, size=(2000, (n + 6) // 7))
    sampled = (starts[:, :, None] + np.arange(7)).reshape(2000, -1)[:, :n]
    weights = np.zeros((2000, n), dtype=float)
    np.add.at(weights, (np.arange(2000)[:, None], sampled), 1)
    weights = weights[:, [day_index[k] for k in keys]]
    weights = weights[weights.sum(axis=1) > 0]
    weights /= weights.sum(axis=1, keepdims=True)

    def interval(values):
        x = np.asarray(values, dtype=float)
        return {
            "estimate": float(x.mean()),
            "paired_block_95": np.quantile(weights @ x, [0.025, 0.975]).tolist(),
        }

    result = {}
    for label in ("combined", "offset_0", "offset_30", "offset_30_minus_0"):
        difference = label == "offset_30_minus_0"
        rows = [daily[k]["offset_30" if difference else label] for k in keys]
        base = [daily[k]["offset_0"] for k in keys]

        def aggregate(get):
            a = np.array([get(r) for r in rows])
            return interval(a - np.array([get(r) for r in base]) if difference else a)

        block = {
            "days": len(keys),
            "periods_per_component": sum(r["periods"] for r in rows),
            "raw_signal_bias_mwh": aggregate(lambda x: x["raw_signal_bias_mwh"]),
        }
        for var in ("G", "P"):
            block[var] = {
                m: aggregate(lambda r: r[var][m])
                for m in (*SCORE_NAMES, "distribution_mean_bias")
            }
            if not difference:
                block[var]["calibrated_pit_bins"] = np.sum(
                    [r[var]["calibrated_pit_bins"] for r in rows], axis=0
                ).tolist()
                block[var]["coverage_90_warning"] = (
                    abs(block[var]["coverage_0.90"]["estimate"] - 0.90) > 0.05
                )
        result[label] = block
    return result


def _run(days, bounds, snapshot_utc, *, output_dir, scope, parent_digest):
    fit_clock = cutoff(date.fromisoformat(bounds["calibration"][0]))
    cal_clock = cutoff(date.fromisoformat(bounds["validation"][0]))
    snapshot = utc(snapshot_utc)
    for split, clock in zip(SPLITS, (fit_clock, cal_clock, snapshot)):
        check_block(days[split], split, clock)
        if any(
            not isinstance(d, OffsetSnapshotDay)
            or not (bounds[split][0] <= str(d.day) <= bounds[split][1])
            for d in days[split]
        ):
            raise ValueError("incorrect v1.2 block or feature lineage")
    if not (
        days["fit"][-1].day
        < days["calibration"][0].day
        <= days["calibration"][-1].day
        < days["validation"][0].day
    ):
        raise ValueError("v1.2 overlapping projection blocks")
    start, end = map(date.fromisoformat, bounds["validation"])
    dates = [start + timedelta(days=j) for j in range((end - start).days + 1)]
    if len(dates) not in (60, 90) or (
        scope == "retrospective_snapshot_validation"
        and len(days["validation"]) < 0.95 * len(dates)
    ):
        raise ValueError("ineligible v1.2 validation calendar")
    dest = Path(output_dir)
    if dest.exists():
        raise FileExistsError("immutable v1.2 output already exists")
    dest.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    models = fit_offset_models(days["fit"], fit_clock)
    fit_seconds = time.monotonic() - started
    if fit_seconds > 3600 or _rss_gib() > 4:
        raise RuntimeError("fit exceeded approved budget")
    cals = {
        m: Calibration.fit(model, days["calibration"], cal_clock)
        for m, model in models.items()
    }
    horizons = sorted({len(d.features.keys) for d in days["validation"]})
    banks = {m: {h: cal.windows(h) for h in horizons} for m, cal in cals.items()}
    for h in horizons:
        if banks[MODELS[0]][h].dates != banks[MODELS[1]][h].dates:
            raise ValueError("donor starts differ between baseline models")
    training = np.concatenate([d.targets for d in days["fit"]])
    sd = training[:, 1].std()
    thresholds = np.quantile(training[:, 0], 0.1), np.quantile(training[:, 1], 0.9)
    daily = {m: {} for m in MODELS}
    offsets = {m: {} for m in MODELS}
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".signal-") as tmp:
        out = Path(tmp) / "run"
        out.mkdir()
        for m, model in models.items():
            folder = out / m
            folder.mkdir()
            cal = cals[m]
            np.savez_compressed(folder / "fit.npz", **model.artifact_arrays())
            np.savez_compressed(folder / "calibration.npz", **cal.artifact_arrays())
            (folder / "donors.json").write_text(
                json.dumps(
                    {
                        str(h): {
                            "eligible_starts": [str(d) for d in bank.dates],
                            "dst_fallback": bank.fallback,
                        }
                        for h, bank in banks[m].items()
                    }
                )
            )
            groups = {}
            for d in days["validation"]:
                if time.monotonic() - started > 14400 or _rss_gib() > 4:
                    raise RuntimeError("v1.2 validation resource limit")
                f = d.features
                margins = model.predict(f)
                bank = banks[m][len(f.keys)]
                paths = _couple(margins, cal, bank, f.origin)
                stats, arrays = score_day(margins, cal, paths, d, sd, thresholds)
                stats["unique_drawn_donors"] = len(np.unique(paths.donor_indices))
                other = _couple(margins, cal, bank, f.origin, seed=1732)
                tail = (other.values[:, :, 0] <= thresholds[0]) & (
                    other.values[:, :, 1] >= thresholds[1]
                )
                stats["sensitivity_seed_1732"] = {
                    "coexceedance_count": int(tail.sum()),
                    "periods": tail.size,
                }
                daily[m][str(d.day)] = stats
                offsets[m][str(d.day)] = score_offsets(d, paths, arrays)
                _stratify(groups, d, arrays, start)
                np.savez_compressed(
                    folder / f"{d.day}.npz",
                    keys=f.keys,
                    native_utc=f.native_start,
                    offset_minutes=f.offsets,
                    signal_versions=np.asarray(f.versions),
                    native_publish_utc=np.repeat(f.hourly_publish, 2),
                    donor_indices=paths.donor_indices,
                    paths=paths.values,
                    weights=paths.weights,
                    **arrays,
                )
            (folder / "strata.json").write_text(
                json.dumps(_stratified_intervals(groups, dates), allow_nan=False)
            )
        report = {
            "daily": daily,
            "paired_baselines": _confidence(daily, dates),
            "offsets_by_date": offsets,
            "offsets_equal_day_summary": {
                m: summarise_offsets(values, dates) for m, values in offsets.items()
            },
            "bias_convention": "prediction minus observation; distribution mean from 1000 equally weighted paths",
            "units": {
                "G": "MWh per half-hour",
                "P": "GBP/MWh",
                "coverage": "fraction",
                "raw_signal_bias_mwh": "MWh per half-hour",
            },
        }
        (out / "validation.json").write_text(json.dumps(report, allow_nan=False))
        hashes = {}
        for p in sorted(out.rglob("*")):
            if p.is_file():
                with p.open("rb") as handle:
                    hashes[p.relative_to(out).as_posix()] = hashlib.file_digest(
                        handle, "sha256"
                    ).hexdigest()
        result = {
            "schema": "isobar.hour-start-reference-validation/1.2",
            "scope": scope,
            "parent_sha256": parent_digest,
            "fit_asof_utc": fit_clock.isoformat(),
            "calibration_asof_utc": cal_clock.isoformat(),
            "snapshot_utc": snapshot.isoformat(),
            "models": list(MODELS),
            "persistence": "unavailable; no independently qualified lag stream",
            "feature_semantics": "floor-hour UTC native predictor at offsets 0 and 30; no provider interval applicability inferred",
            "target_semantics": "frozen latest FUELHH fixed 1/200 share and indicative DISEBSP snapshot; historical label publication unproved",
            "dates": {s: [str(d.day) for d in days[s]] for s in SPLITS},
            "validation_periods": sum(len(d.features.keys) for d in days["validation"]),
            "validation_calendar_days": len(dates),
            "fit_seconds": fit_seconds,
            "wall_seconds": time.monotonic() - started,
            "peak_rss_gib": _rss_gib(),
            "files_sha256": hashes,
        }
        (out / "manifest.json").write_text(
            json.dumps(result, indent=2, allow_nan=False)
        )
        os.rename(out, dest)
    return result


def run_signal_validation(
    *, projection_paths, permit, trusted_permit_sha256, output_dir
):
    """Check the auditor-pinned v1.2 permit before opening any model-input bytes."""
    from .signal_freeze import require_signal_permit

    require_signal_permit(permit, trusted_freeze_sha256=trusted_permit_sha256)
    if set(projection_paths) != set(SPLITS) or set(permit["projection_sha256"]) != set(
        SPLITS
    ):
        raise ValueError("exactly three v1.2 model projections required")
    days = {}
    for split in SPLITS:
        payload = Path(projection_paths[split]).read_bytes()
        if hashlib.sha256(payload).hexdigest() != permit["projection_sha256"][split]:
            raise ValueError("v1.2 model projection differs from signed manifest")
        rows = json.loads(payload)
        if not isinstance(rows, list) or any(
            not isinstance(r, dict) or r.get("split") != split for r in rows
        ):
            raise ValueError("split projection invalid")
        if [r["date"] for r in rows] != permit["eligible_days"][split]:
            raise ValueError("v1.2 common-day mask mismatch")
        days[split] = [OffsetSnapshotDay.from_mapping(row) for row in rows]
    return _run(
        days,
        permit["boundaries"],
        permit["snapshot_utc"],
        output_dir=output_dir,
        scope="retrospective_snapshot_validation",
        parent_digest=trusted_permit_sha256,
    )
