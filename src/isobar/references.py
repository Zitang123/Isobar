"""Phase 2 empirical reference forecasts. Target columns are MWh and GBP/MWh."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Mapping

import numpy as np

from .calendar import LONDON, cutoff, maturity, slots as utc_slots

MODELS = ("persistence", "seasonal", "official_residual")
MIN_POOL = 30


def utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("expected a timezone-aware instant")
    return value.astimezone(timezone.utc)


def calendar(day):
    return np.fromiter((int(t.timestamp()) for t in utc_slots(day)), dtype=np.int64)


def readonly(data, shape, dtype=float):
    values = np.asarray(data, dtype=dtype)
    if values.shape != shape or not np.isfinite(values).all():
        raise ValueError(f"non-finite data or wrong shape (expected {shape})")
    return np.frombuffer(values.tobytes(), dtype=values.dtype).reshape(shape)


def instants(values):
    return np.asarray([utc(t).timestamp() for t in values], dtype=np.float64)


def time_matrix(values):
    return np.array([instants(pair) for pair in values], dtype=np.float64)


@dataclass(frozen=True)
class DayFeatures:
    day: date
    keys: np.ndarray
    basis: np.ndarray
    lags: np.ndarray
    lag_keys: np.ndarray
    feature_available: np.ndarray

    def __post_init__(self):
        keys = calendar(self.day)
        h = len(keys)
        for name, shape in (
            ("keys", (h,)),
            ("basis", (h,)),
            ("lags", (h, 2)),
            ("lag_keys", (h, 2)),
            ("feature_available", (h,)),
        ):
            object.__setattr__(self, name, readonly(getattr(self, name), shape))
        if not np.array_equal(self.keys, keys):
            raise ValueError("incomplete or unordered UTC settlement-day keys")
        if (self.basis < 0).any() or (self.basis > 50).any():
            raise ValueError("observed official shape outside [0,50] MWh")
        if ((self.lags[:, 0] < 0) | (self.lags[:, 0] > 50)).any():
            raise ValueError("invalid observed energy lag")
        if (self.feature_available > self.origin.timestamp()).any():
            raise ValueError("feature evidence postdates decision")
        if (self.lag_keys + 1800 > self.feature_available[:, None]).any():
            raise ValueError("lag interval had not ended by feature release")
        self.check_lag_slots()

    @property
    def origin(self):
        return cutoff(self.day)

    def cells(self):
        weekend = int(self.day.weekday() >= 5)
        return [
            (weekend, ts.hour * 2 + ts.minute // 30)
            for ts in (datetime.fromtimestamp(t, LONDON) for t in self.keys)
        ]

    def check_lag_slots(self):
        for slot, pair in zip(self.keys, self.lag_keys):
            local = datetime.fromtimestamp(slot, LONDON)
            for key in pair:
                previous = datetime.fromtimestamp(key, LONDON)
                if (
                    previous.time() != local.time()
                    or (local.date() - previous.date()).days > 14
                ):
                    raise ValueError(
                        "lag must match local half-hour within the 14-day delivery lookback"
                    )


@dataclass(frozen=True)
class ReferenceDay:
    features: DayFeatures
    split: str
    targets: np.ndarray
    target_available: np.ndarray

    @property
    def day(self):
        return self.features.day

    @property
    def mature(self):
        return maturity(self.day)

    def __post_init__(self):
        if self.split not in ("fit", "calibration", "validation"):
            raise ValueError("Phase 2 cannot open test or guard targets")
        shape = (len(self.features.keys), 2)
        object.__setattr__(self, "targets", readonly(self.targets, shape))
        object.__setattr__(
            self, "target_available", readonly(self.target_available, shape)
        )
        if ((self.targets[:, 0] < 0) | (self.targets[:, 0] > 50)).any():
            raise ValueError("invalid observation; reject before forecasting")
        if (
            (self.target_available < self.features.keys[:, None] + 1800)
            | (self.target_available > self.mature.timestamp())
        ).any():
            raise ValueError("label release outside eligible D+7 vintage")

    @classmethod
    def from_mapping(cls, data: Mapping):
        if data["split"] not in ("fit", "calibration", "validation"):
            raise ValueError("Phase 2 rejects this split")
        day = date.fromisoformat(data["date"])
        features = DayFeatures(
            day,
            instants(data["delivery_utc"]),
            data["basis_mwh"],
            data["lags"],
            time_matrix(data["lag_delivery_utc"]),
            instants(data["feature_available_utc"]),
        )
        return cls(
            features,
            data["split"],
            data["targets"],
            time_matrix(data["target_available_utc"]),
        )


def check_block(days, split, asof=None):
    dates = [d.day for d in days]
    if not dates or dates != sorted(set(dates)) or any(d.split != split for d in days):
        raise ValueError(f"empty, unordered, duplicate or wrong-split day in {split}")
    if asof is not None and any(d.mature > utc(asof) for d in days):
        raise ValueError(f"immature {split} label vintage at freeze")


def _groups(cell):
    return (f"cell_{cell[0]}_{cell[1]}", f"slot_{cell[1]}", "all")


def _add(pools, cell, value):
    for key in _groups(cell):
        pools[key].append(value)


def _select(pools, cell):
    for key in _groups(cell):
        if len(pools.get(key, ())) >= MIN_POOL:
            return pools[key], key
    raise ValueError("fewer than 30 eligible samples in all backoff pools")


@dataclass(frozen=True)
class Marginal:
    """Sorted equiprobable support, with repeated censored values retained."""

    values: np.ndarray

    def quantile(self, q, calibration=None):
        q = np.asarray(q, dtype=float)
        if np.any(~np.isfinite(q) | (q < 0) | (q > 1)):
            raise ValueError("quantile probabilities outside [0,1]")
        # Search the calibrated CDF jumps directly. Multiplying the inverse
        # probability by n and taking ceil can advance one atom on rounded ties.
        cdf = np.arange(1, len(self.values) + 1, dtype=float) / len(self.values)
        if calibration is not None:
            cdf = calibration.forward(cdf)
        return self.values[np.searchsorted(cdf, q, side="left")]

    def bounds(self, y):
        return tuple(
            self.values.searchsorted(y, side=side) / len(self.values)
            for side in ("left", "right")
        )


@dataclass(frozen=True)
class MarginalDay:
    day: date
    keys: np.ndarray
    model: str
    slots: tuple
    pool_levels: tuple


@dataclass
class Reference:
    name: str
    fit_asof: datetime
    centres: dict
    errors: tuple

    def predict(self, features: DayFeatures):
        if features.origin < self.fit_asof:
            raise ValueError("model fit is newer than forecast origin")
        slots, levels = [], []
        for i, cell in enumerate(features.cells()):
            margins, selected = [], []
            for target in (0, 1):
                if self.name == "persistence":
                    centre = features.lags[i, target]
                elif self.name == "official_residual" and target == 0:
                    centre = features.basis[i]
                else:
                    centre = self.centres[cell][0][target]
                residual, pool = _select(self.errors[target], cell)
                values = residual + centre
                if target == 0:
                    values = np.clip(values, 0.0, 50.0)
                margins.append(Marginal(values))
                selected.append(pool)
            slots.append(tuple(margins))
            levels.append(tuple(selected))
        return MarginalDay(
            features.day, features.keys, self.name, tuple(slots), tuple(levels)
        )

    def artifact_arrays(self):
        """Complete fit state suitable for the private numeric artifact (no pickles)."""
        items = {
            f"error_{t}_{key}": val
            for t in (0, 1)
            for key, val in self.errors[t].items()
        }
        items["centres"] = np.asarray(
            [self.centres[(w, s)][0] for w in (0, 1) for s in range(48)]
        )
        items["centre_pools"] = np.asarray(
            [self.centres[(w, s)][1] for w in (0, 1) for s in range(48)]
        )
        return items


def fit_references(days, fit_asof_utc):
    """Fit all controls once, using only eligible parameter-fit days."""
    check_block(days, "fit", fit_asof_utc)
    history = defaultdict(list)
    residuals = {m: (defaultdict(list), defaultdict(list)) for m in MODELS}
    next_mature = 0
    for day in days:
        # A preceding day's D+7 vintage can still be unavailable at this historical origin.
        while (
            next_mature < len(days) and days[next_mature].mature <= day.features.origin
        ):
            prior = days[next_mature]
            for cell, obs in zip(prior.features.cells(), prior.targets):
                _add(history, cell, obs)
            next_mature += 1
        medians, daily_levels = {}, {}
        for i, cell in enumerate(day.features.cells()):
            if len(history.get("all", ())) >= MIN_POOL and cell not in medians:
                sample, level = _select(history, cell)
                if level not in daily_levels:
                    daily_levels[level] = np.median(sample, axis=0)
                medians[cell] = daily_levels[level]
            actual = day.targets[i]
            for t in (0, 1):
                _add(
                    residuals["persistence"][t],
                    cell,
                    actual[t] - day.features.lags[i, t],
                )
            _add(
                residuals["official_residual"][0],
                cell,
                actual[0] - day.features.basis[i],
            )
            if cell in medians:
                diff = actual - medians[cell]
                for t in (0, 1):
                    _add(residuals["seasonal"][t], cell, diff[t])
                _add(residuals["official_residual"][1], cell, diff[1])
    for prior in days[next_mature:]:
        for cell, obs in zip(prior.features.cells(), prior.targets):
            _add(history, cell, obs)
    centres = {}
    cache = {}
    for w in (0, 1):
        for s in range(48):
            pool, level = _select(history, (w, s))
            if level not in cache:
                cache[level] = np.median(pool, axis=0)
            centres[(w, s)] = cache[level], level
    models = {}
    for name, pools in residuals.items():
        errors = tuple(
            {key: np.sort(values) for key, values in table.items()} for table in pools
        )
        if any(len(t.get("all", [])) < MIN_POOL for t in errors):
            raise ValueError(f"insufficient fit residuals for {name}")
        models[name] = Reference(name, utc(fit_asof_utc), centres, errors)
    return models
