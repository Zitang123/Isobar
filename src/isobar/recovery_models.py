"""Study v1.1 snapshot baselines. No holdout reader, target lags or contract optimisation."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .calendar import LONDON, cutoff
from .diagnostics import _rss_gib, _stratified_intervals, _stratify, score_day
from .references import (
    MIN_POOL,
    Marginal,
    MarginalDay,
    _add,
    _select,
    calendar,
    check_block,
    instants,
    readonly,
    time_matrix,
    utc,
)
from .scenarios import Calibration, ScenarioDay, rng_for

MODELS = ("windfor_residual", "seasonal")
SPLITS = ("fit", "calibration", "validation")
DATE_FIELDS = {
    "date",
    "split",
    "delivery_utc",
    "hourly_start_utc",
    "hourly_forecast_mw",
    "hourly_publish_utc",
    "targets",
    "target_version_utc",
}
UTC = timezone.utc


@dataclass(frozen=True)
class SignalDay:
    day: date
    keys: np.ndarray
    hourly_keys: np.ndarray
    hourly_forecast_mw: np.ndarray
    hourly_publish: np.ndarray

    def __post_init__(self):
        intervals = calendar(self.day)
        h = len(intervals)
        for field, n in (
            ("keys", h),
            ("hourly_keys", h // 2),
            ("hourly_forecast_mw", h // 2),
            ("hourly_publish", h // 2),
        ):
            object.__setattr__(self, field, readonly(getattr(self, field), (n,)))
        if not np.array_equal(self.keys, intervals) or not np.array_equal(
            self.hourly_keys, intervals[::2]
        ):
            raise ValueError(
                "forecast must cover the exact native UTC hours of the settlement day"
            )
        if np.any(self.hourly_forecast_mw < 0):
            raise ValueError("negative WINDFOR forecast")
        if np.any(self.hourly_publish > self.origin.timestamp()):
            raise ValueError("WINDFOR publication after cutoff")

    @property
    def origin(self):
        return cutoff(self.day)

    @property
    def wind_mwh(self):
        """Forecast signal mapped to its two half-hours in fixed 1/200 share units."""
        return np.repeat(self.hourly_forecast_mw / 400.0, 2)

    @property
    def contract_basis_mwh(self):
        return np.minimum(self.wind_mwh, 50.0)

    def cells(self):
        group = int(self.day.weekday() >= 5)
        return [
            (group, ts.hour * 2 + ts.minute // 30)
            for ts in (datetime.fromtimestamp(t, LONDON) for t in self.keys)
        ]


@dataclass(frozen=True)
class SnapshotDay:
    features: SignalDay
    split: str
    targets: np.ndarray
    version_utc: np.ndarray

    def __post_init__(self):
        if self.split not in SPLITS:
            raise ValueError("successor baseline cannot read guard or test labels")
        shape = (len(self.features.keys), 2)
        for field in ("targets", "version_utc"):
            object.__setattr__(self, field, readonly(getattr(self, field), shape))
        if np.any(self.targets[:, 0] < 0):
            raise ValueError("negative observed generation")
        if np.any(self.version_utc < self.features.keys[:, None] + 1800):
            raise ValueError("label version predates interval end")

    @property
    def day(self):
        return self.features.day

    @property
    def mature(self):
        # Latest per-day *known version time*, which can be later than D+7.
        # A recorded creation timestamp does not establish historical publication.
        return datetime.fromtimestamp(self.version_utc.max(), UTC)

    @classmethod
    def from_mapping(cls, row):
        if (
            not isinstance(row, dict)
            or set(row) != DATE_FIELDS
            or row["split"] not in SPLITS
        ):
            raise ValueError("unknown fields or forbidden split in snapshot projection")
        feature = SignalDay(
            date.fromisoformat(row["date"]),
            instants(row["delivery_utc"]),
            instants(row["hourly_start_utc"]),
            row["hourly_forecast_mw"],
            instants(row["hourly_publish_utc"]),
        )
        return cls(
            feature,
            row["split"],
            row["targets"],
            time_matrix(row["target_version_utc"]),
        )


@dataclass
class SnapshotReference:
    name: str
    fit_asof: datetime
    centres: dict
    errors: tuple

    def predict(self, features: SignalDay):
        if not isinstance(features, SignalDay) or features.origin < self.fit_asof:
            raise ValueError(
                "origin-safe decision-only WINDFOR/calendar features required"
            )
        slots, levels = [], []
        signal = features.wind_mwh
        for i, cell in enumerate(features.cells()):
            values, groups = [], []
            for t in (0, 1):
                centre = (
                    signal[i]
                    if t == 0 and self.name == "windfor_residual"
                    else self.centres[cell][0][t]
                )
                errors, level = _select(self.errors[t], cell)
                shifted = centre + errors
                values.append(Marginal(np.maximum(shifted, 0.0) if t == 0 else shifted))
                groups.append(level)
            slots.append(tuple(values))
            levels.append(tuple(groups))
        return MarginalDay(
            features.day, features.keys, self.name, tuple(slots), tuple(levels)
        )

    def artifact_arrays(self):
        # The shared artifact format contains empirical error pools and median lookup tables.
        result = {
            f"error_{t}_{key}": v
            for t, table in enumerate(self.errors)
            for key, v in table.items()
        }
        cells = [(w, s) for w in (0, 1) for s in range(48)]
        result["centres"] = np.array([self.centres[c][0] for c in cells])
        result["centre_pools"] = np.array([self.centres[c][1] for c in cells])
        return result


def _fit(days, fit_asof):
    check_block(days, "fit", fit_asof)
    history = [defaultdict(list), defaultdict(list)]
    residual = {m: [defaultdict(list), defaultdict(list)] for m in MODELS}
    # Version release/creation can be out of delivery order. Exclude a late revised
    # vintage from earlier seasonal centres even when other older days have matured.
    events = [
        sorted(
            (d.version_utc[i, t], d.features.keys[i], cell, d.targets[i, t])
            for d in days
            for i, cell in enumerate(d.features.cells())
        )
        for t in (0, 1)
    ]
    cursor = [0, 0]

    def advance(when):
        for t in (0, 1):
            while cursor[t] < len(events[t]) and events[t][cursor[t]][0] <= when:
                _, _, cell, value = events[t][cursor[t]]
                _add(history[t], cell, value)
                cursor[t] += 1

    for d in days:
        advance(d.features.origin.timestamp())
        cache = [{}, {}]
        for i, (cell, signal) in enumerate(
            zip(d.features.cells(), d.features.wind_mwh)
        ):
            _add(residual["windfor_residual"][0], cell, d.targets[i, 0] - signal)
            for t in (0, 1):
                if len(history[t]["all"]) < MIN_POOL:
                    continue
                pool, level = _select(history[t], cell)
                if level not in cache[t]:
                    cache[t][level] = float(np.median(pool))
                error = d.targets[i, t] - cache[t][level]
                _add(residual["seasonal"][t], cell, error)
                if t == 1:
                    _add(residual["windfor_residual"][1], cell, error)
    advance(utc(fit_asof).timestamp())
    centres = {}
    medians = [{}, {}]
    for w in (0, 1):
        for s in range(48):
            vals, groups = [], []
            for t in (0, 1):
                pool, level = _select(history[t], (w, s))
                if level not in medians[t]:
                    medians[t][level] = float(np.median(pool))
                vals.append(medians[t][level])
                groups.append(level)
            centres[(w, s)] = vals, groups
    result = {}
    for model, groups in residual.items():
        if any(len(table["all"]) < MIN_POOL for table in groups):
            raise ValueError("insufficient chronological residuals")
        result[model] = SnapshotReference(
            model,
            utc(fit_asof),
            centres,
            tuple({key: np.sort(v) for key, v in table.items()} for table in groups),
        )
    return result


def _couple(margins, calibration, bank, origin, seed=1731):
    """Same midpoint ranks and shared donor tie order as v1.0; energy has no upper bound."""
    h, n = len(margins.keys), 1000
    if (
        margins.model != calibration.model
        or bank.model != margins.model
        or utc(origin) < calibration.asof
    ):
        raise ValueError("scenario inputs disagree on model or calibration clock")
    if len(set(bank.dates)) < 100 or bank.pits.shape != (len(bank.dates), h, 2):
        raise ValueError("insufficient or misaligned donor paths")
    rng = rng_for(seed, margins.day)
    draws = rng.integers(len(bank.dates), size=n)
    order = rng.permutation(n)
    donor = bank.pits[draws[order]]
    ranks = np.argsort(np.argsort(donor, axis=0, kind="stable"), axis=0, kind="stable")
    q = (np.arange(n) + 0.5) / n
    values = np.empty((n, h, 2))
    for i, slot in enumerate(margins.slots):
        for t in (0, 1):
            values[order, i, t] = slot[t].quantile(q, calibration.maps[t])[
                ranks[:, i, t]
            ]
    if not np.isfinite(values).all() or (values[:, :, 0] < 0).any():
        raise ValueError("invalid v1.1 scenario")
    return ScenarioDay(values, np.full(n, 1 / n), draws, margins.keys, bank.fallback)


def _confidence(daily, dates):
    """Paired rolling calendar blocks for validation differences and joint diagnostics."""
    n = len(dates)
    lookup = {day.isoformat(): i for i, day in enumerate(dates)}
    rng = rng_for(1733, "validation")
    starts = rng.integers(n - 7 + 1, size=(2000, (n + 6) // 7))
    boot = (starts[:, :, None] + np.arange(7)).reshape(2000, -1)[:, :n]

    def describe(observations):
        vector = np.full(n, np.nan)
        for day, value in observations.items():
            if value is not None:
                vector[lookup[day]] = value
        selected = vector[boot]
        counts = np.isfinite(selected).sum(axis=1)
        defined = counts > 0
        if not defined.any():
            return {"defined_days": 0, "mean": None, "paired_95": None}
        means = np.nansum(selected[defined], axis=1) / counts[defined]
        return {
            "defined_days": int(np.isfinite(vector).sum()),
            "mean": float(np.nanmean(vector)),
            "paired_95": np.quantile(means, [0.025, 0.975]).tolist(),
        }

    compare = {}
    for variable in ("G", "P"):
        compare[variable] = {}
        for metric in ("pinball", "crps", "coverage_0.90", "width_0.90"):
            compare[variable][metric] = describe(
                {
                    day: scores[variable][metric]
                    - daily["seasonal"][day][variable][metric]
                    for day, scores in daily["windfor_residual"].items()
                }
            )
    joint = {}
    for model, records in daily.items():
        estimates = defaultdict(dict)
        for day, row in records.items():
            loss = row["multivariate"]
            estimates["energy_score"][day] = loss["joint_energy_score"]
            estimates["coexceedance_frequency_error"][day] = (
                loss["scenario_low_wind_high_price_count"] / loss["scenario_periods"]
                - loss["actual_low_wind_high_price_count"] / loss["actual_periods"]
            )
            for name, value in loss["dependence"].items():
                estimates[name][day] = (
                    None
                    if value["actual"] is None or value["scenario"] is None
                    else value["scenario"] - value["actual"]
                )
        joint[model] = {name: describe(rows) for name, rows in estimates.items()}
    return {"windfor_residual_minus_seasonal": compare, "joint_diagnostics": joint}


def _run(days, bounds, snapshot_utc, *, output_dir, scope, parent_digest):
    fit_asof = cutoff(date.fromisoformat(bounds["calibration"][0]))
    cal_asof = cutoff(date.fromisoformat(bounds["validation"][0]))
    snapshot = utc(snapshot_utc)
    for split, clock in zip(SPLITS, (fit_asof, cal_asof, snapshot)):
        check_block(days[split], split, clock)
        lo, hi = map(date.fromisoformat, bounds[split])
        if days[split][0].day < lo or days[split][-1].day > hi:
            raise ValueError(f"{split} dates outside approved block")
    start, end = map(date.fromisoformat, bounds["validation"])
    calendar_days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    if len(calendar_days) not in (60, 90):
        raise ValueError("only 60/90-day validation spans supported")
    if not (
        days["fit"][-1].day
        < days["calibration"][0].day
        <= days["calibration"][-1].day
        < start
    ):
        raise ValueError("role clocks or dates overlap")
    if scope == "retrospective_snapshot_validation" and len(
        days["validation"]
    ) < 0.95 * len(calendar_days):
        raise ValueError("frozen validation common calendar below 95% completeness")
    dst = Path(output_dir)
    if dst.exists():
        raise FileExistsError(f"immutable result already exists: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    tic = time.monotonic()
    models = _fit(days["fit"], fit_asof)
    fit_time = time.monotonic() - tic
    if fit_time > 3600 or _rss_gib() > 4:
        raise RuntimeError("reference fit exceeded budget")
    cals = {
        name: Calibration.fit(model, days["calibration"], cal_asof)
        for name, model in models.items()
    }
    horizons = sorted({len(d.features.keys) for d in days["validation"]})
    banks = {name: {h: cal.windows(h) for h in horizons} for name, cal in cals.items()}
    for h in horizons:
        if banks[MODELS[0]][h].dates != banks[MODELS[1]][h].dates:
            raise ValueError("reference models disagree on eligible donor starts")
    train = np.concatenate([d.targets for d in days["fit"]])
    sd = float(train[:, 1].std())
    thresholds = np.quantile(train[:, 0], 0.1), np.quantile(train[:, 1], 0.9)
    daily = {name: {} for name in MODELS}
    with tempfile.TemporaryDirectory(dir=dst.parent, prefix=".phase2r-") as temporary:
        work = Path(temporary) / "generation"
        work.mkdir()
        for name, model in models.items():
            folder = work / name
            folder.mkdir()
            np.savez_compressed(folder / "fit.npz", **model.artifact_arrays())
            cal = cals[name]
            np.savez_compressed(folder / "calibration.npz", **cal.artifact_arrays())
            (folder / "donor-banks.json").write_text(
                json.dumps(
                    {
                        str(h): {
                            "dates": [str(d) for d in bank.dates],
                            "length_fallback": bank.fallback,
                        }
                        for h, bank in banks[name].items()
                    }
                )
            )
            groups = {}
            for d in days["validation"]:
                if time.monotonic() - tic > 4 * 3600 or _rss_gib() > 4:
                    raise RuntimeError("validation resource budget exceeded")
                f = d.features
                marg = model.predict(f)
                bank = banks[name][len(f.keys)]
                scenario = _couple(marg, cal, bank, f.origin)
                stats, arrays = score_day(marg, cal, scenario, d, sd, thresholds)
                stats["unique_drawn_donors"] = len(np.unique(scenario.donor_indices))
                alt = _couple(marg, cal, bank, f.origin, seed=1732)
                joint = (alt.values[:, :, 0] <= thresholds[0]) & (
                    alt.values[:, :, 1] >= thresholds[1]
                )
                stats["sensitivity_seed_1732"] = {
                    "unique_drawn_donors": int(len(np.unique(alt.donor_indices))),
                    "coexceedance_count": int(joint.sum()),
                    "periods": joint.size,
                }
                daily[name][d.day.isoformat()] = stats
                _stratify(groups, d, arrays, start)
                np.savez_compressed(
                    folder / f"{d.day}.npz",
                    keys=scenario.keys,
                    weights=scenario.weights,
                    paths=scenario.values,
                    donor_indices=scenario.donor_indices,
                    **arrays,
                )
            (folder / "strata.json").write_text(
                json.dumps(
                    _stratified_intervals(groups, calendar_days), allow_nan=False
                )
            )
        (work / "validation.json").write_text(
            json.dumps(
                {"daily": daily, "paired": _confidence(daily, calendar_days)},
                allow_nan=False,
            )
        )
        hashes = {}
        for p in sorted(work.rglob("*")):
            if p.is_file():
                with p.open("rb") as stream:
                    hashes[p.relative_to(work).as_posix()] = hashlib.file_digest(
                        stream, "sha256"
                    ).hexdigest()
        manifest = {
            "schema": "isobar.snapshot-reference-validation/1.1",
            "scope": scope,
            "parent_sha256": parent_digest,
            "fit_asof_utc": fit_asof.isoformat(),
            "calibration_asof_utc": cal_asof.isoformat(),
            "snapshot_utc": snapshot.isoformat(),
            "models": list(MODELS),
            "persistence": {
                "status": "unavailable",
                "reason": "No separately qualified previous-origin signal or historically observable outturn-lag projection was admitted.",
            },
            "target_units": [
                "MWh per half-hour, fixed 1/200 FUELHH share",
                "GBP/MWh, latest indicative DISEBSP",
            ],
            "signal": "archived decision-time WINDFOR hourly MW; F/400 per half-hour as model centre; contract limit only affects B",
            "label_interpretation": "Retrospective latest versions; known creation timestamps alone cannot establish public training availability.",
            "dates": {s: [str(d.day) for d in days[s]] for s in SPLITS},
            "validation_calendar_days": len(calendar_days),
            "validation_periods": sum(len(d.features.keys) for d in days["validation"]),
            "fit_seconds": fit_time,
            "wall_seconds": time.monotonic() - tic,
            "peak_rss_gib": _rss_gib(),
            "array_evidence": "private",
            "files_sha256": hashes,
        }
        (work / "manifest.json").write_text(
            json.dumps(manifest, allow_nan=False, indent=2)
        )
        os.rename(work, dst)
    return manifest


def run_recovery_validation(
    *, projection_paths, permit, trusted_permit_sha256, output_dir
):
    """Run only the modelling projection approved by the independent v1.1 auditor.

    Verify the permit before touching projected bytes, then decode exactly the
    authenticated bytes. The worker never receives the raw archive or test file.
    """
    from .recovery_freeze import require_recovery_permit

    require_recovery_permit(permit, trusted_freeze_sha256=trusted_permit_sha256)
    if set(projection_paths) != set(SPLITS) or set(permit["projection_sha256"]) != set(
        SPLITS
    ):
        raise ValueError(
            "exactly three modelling projections required; test labels forbidden"
        )
    bounds = permit["boundaries"]
    days = {}
    for split in SPLITS:
        payload = Path(projection_paths[split]).read_bytes()
        if hashlib.sha256(payload).hexdigest() != permit["projection_sha256"][split]:
            raise ValueError(
                f"{split} projection differs from independently sealed hash"
            )
        rows = json.loads(payload)
        if not isinstance(rows, list) or any(row.get("split") != split for row in rows):
            raise ValueError("incorrect modelling projection split")
        if [row["date"] for row in rows] != permit["eligible_days"][split]:
            raise ValueError("ordered projection differs from eligible common-day mask")
        days[split] = [SnapshotDay.from_mapping(row) for row in rows]
    return _run(
        days,
        bounds,
        permit["snapshot_utc"],
        output_dir=output_dir,
        scope="retrospective_snapshot_validation",
        parent_digest=trusted_permit_sha256,
    )
