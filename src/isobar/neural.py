"""Registered CPU neural marginals for the v1.2 hour-start features and PIT coupling."""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import datetime

import numpy as np
from scipy.special import expit, ndtr, ndtri, stdtr, stdtrit

from .references import MarginalDay, check_block, utc
from .signal_models import HourStartFeatures, OffsetSnapshotDay

FEATURES = (
    "wind_mwh",
    "slot_sin",
    "slot_cos",
    "year_sin",
    "year_cos",
    "weekend",
    "horizon_hours",
    "offset_minutes",
)
SCALE_FLOOR = 0.01
SD_FLOOR = 1e-6
SEED = 1729
EPOCHS = 20
BATCH_DAYS = 32
T_DF = 4
T_NLL_CONSTANT = (
    0.5 * math.log(T_DF * math.pi) + math.lgamma(T_DF / 2) - math.lgamma((T_DF + 1) / 2)
)


def feature_matrix(f):
    if not isinstance(f, HourStartFeatures):
        raise ValueError("Requires registered decision-time hour-start features")
    slot_angle = np.array([2 * np.pi * slot / 48 for _, slot in f.cells()])
    year_angle = (
        2
        * np.pi
        * (f.day.timetuple().tm_yday - 1)
        / (365 + calendar.isleap(f.day.year))
    )
    n = len(slot_angle)
    return np.column_stack(
        (
            f.wind_mwh,
            np.sin(slot_angle),
            np.cos(slot_angle),
            np.full(n, np.sin(year_angle)),
            np.full(n, np.cos(year_angle)),
            np.full(n, f.day.weekday() >= 5),
            (f.keys - f.origin.timestamp()) / 3600,
            f.offsets,
        )
    )


def initialize(rng):
    parameters = {}
    for i, (n_in, n_out) in enumerate(((len(FEATURES), 32), (32, 32), (32, 5))):
        limit = np.sqrt(6 / (n_in + n_out))
        parameters[f"w{i}"] = rng.uniform(-limit, limit, (n_in, n_out))
        parameters[f"b{i}"] = np.zeros(n_out)
    return parameters


def forward(x, parameters):
    layer1 = np.tanh(x @ parameters["w0"] + parameters["b0"])
    layer2 = np.tanh(layer1 @ parameters["w1"] + parameters["b1"])
    return layer2 @ parameters["w2"] + parameters["b2"], layer1, layer2


def negative_log_likelihood(raw, target, price_mean, price_sd):
    """Return per-slot equally weighted NLL and its derivative with respect to five heads."""
    a, mu, b, loc, c = raw.T
    generation, price = target.T
    if (generation < 0).any() or price_sd <= 0 or not np.isfinite(target).all():
        raise ValueError("Invalid observations or training price scale")
    zero = generation == 0
    positive = ~zero
    sigma = SCALE_FLOOR + np.logaddexp(0.0, b)
    scale = SCALE_FLOOR + np.logaddexp(0.0, c)
    nll_g = np.where(zero, np.logaddexp(0.0, -a), np.logaddexp(0.0, a))
    gradient = np.zeros_like(raw)
    gradient[:, 0] = expit(a) - zero
    log_g = np.log(generation[positive])
    standardized = (log_g - mu[positive]) / sigma[positive]
    nll_g[positive] += (
        0.5 * (np.log(2 * np.pi) + standardized**2) + np.log(sigma[positive]) + log_g
    )
    gradient[positive, 1] = -standardized / sigma[positive]
    gradient[positive, 2] = (1 - standardized**2) * expit(b[positive]) / sigma[positive]

    z = ((price - price_mean) / price_sd - loc) / scale
    nll_p = (
        T_NLL_CONSTANT
        + np.log(price_sd * scale)
        + 0.5 * (T_DF + 1) * np.log1p(z**2 / T_DF)
    )
    gradient[:, 3] = -(T_DF + 1) * z / (scale * (T_DF + z**2))
    gradient[:, 4] = (1 - (T_DF + 1) * z**2 / (T_DF + z**2)) * expit(c) / scale
    return 0.5 * (nll_g + nll_p), 0.5 * gradient


def loss_gradient(x, target, weights, parameters, price_mean, price_sd):
    raw, h1, h2 = forward(x, parameters)
    nll, d3 = negative_log_likelihood(raw, target, price_mean, price_sd)
    d3 *= weights[:, None]
    d2 = (d3 @ parameters["w2"].T) * (1 - h2 * h2)
    d1 = (d2 @ parameters["w1"].T) * (1 - h1 * h1)
    gradient = {
        "w0": x.T @ d1,
        "b0": d1.sum(axis=0),
        "w1": h1.T @ d2,
        "b1": d2.sum(axis=0),
        "w2": h2.T @ d3,
        "b2": d3.sum(axis=0),
    }
    return float(weights @ nll), gradient


def _probability_tails(q, calibration):
    p = np.asarray(q, dtype=float)
    if not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
        raise ValueError("Probability outside [0,1]")
    if calibration is None:
        return p, p, 1 - p
    # Use reversed survival knots to retain finite interior quantiles when 1-survival rounds to 1.
    survival = np.interp(1 - p, 1 - calibration.y[::-1], 1 - calibration.x[::-1])
    return p, calibration.inverse(p), survival


@dataclass(frozen=True)
class HurdleLognormal:
    logit: float
    mu: float
    sigma: float

    def bounds(self, y):
        mass = expit(self.logit)
        if y == 0:
            return 0.0, float(mass)
        if y < 0:
            return 0.0, 0.0
        z = (np.log(y) - self.mu) / self.sigma
        weight = expit(-self.logit)
        # Work in the smaller tail so numerical cancellation cannot produce a CDF above one.
        prob = float(1.0 - weight * ndtr(-z) if z >= 0 else mass + weight * ndtr(z))
        return prob, prob

    def quantile(self, q, calibration=None):
        p, lower, upper = _probability_tails(q, calibration)
        mass = expit(self.logit)
        weight = expit(-self.logit)
        mapped_mass = mass if calibration is None else calibration.forward(mass)
        positive = p > mapped_mass
        out = np.zeros(p.shape)
        if positive.any():
            survival = np.clip(upper[positive] / weight, 0.0, 1.0)
            if calibration is None:
                cdf = (lower[positive] - mass) / weight
            else:
                above_atom = calibration.x > mass
                cdf = np.interp(
                    p[positive],
                    np.r_[mapped_mass, calibration.y[above_atom]],
                    np.r_[0.0, (calibration.x[above_atom] - mass) / weight],
                )
            cdf = np.clip(cdf, 0.0, 1.0)
            z = np.where(survival < 0.5, -ndtri(survival), ndtri(cdf))
            out[positive] = np.exp(self.mu + self.sigma * z)
        return out


@dataclass(frozen=True)
class SignedStudentT:
    loc: float
    scale: float

    def bounds(self, y):
        p = float(stdtr(T_DF, (y - self.loc) / self.scale))
        return p, p

    def quantile(self, q, calibration=None):
        p, lower, upper = _probability_tails(q, calibration)
        values = np.empty_like(p)
        values[p == 0] = -np.inf
        values[p == 1] = np.inf
        interior = (p > 0) & (p < 1)
        lower_half = interior & (lower <= 0.5)
        upper_half = interior & ~lower_half
        values[lower_half] = self.loc + self.scale * stdtrit(T_DF, lower[lower_half])
        values[upper_half] = self.loc - self.scale * stdtrit(T_DF, upper[upper_half])
        return values


@dataclass
class NeuralReference:
    fit_asof: datetime
    parameters: dict
    x_mean: np.ndarray
    x_sd: np.ndarray
    price_mean: float
    price_sd: float
    epoch_nll: np.ndarray
    name = "neural"

    def predict(self, features):
        if (
            not isinstance(features, HourStartFeatures)
            or features.origin < self.fit_asof
        ):
            raise ValueError(
                "Prediction precedes fit availability or lacks hour-start lineage"
            )
        x = (feature_matrix(features) - self.x_mean) / self.x_sd
        outputs = forward(x, self.parameters)[0]
        if not np.isfinite(outputs).all():
            raise ValueError("Nonfinite neural head")
        slots = tuple(
            (
                HurdleLognormal(a, mu, SCALE_FLOOR + np.logaddexp(0.0, b)),
                SignedStudentT(
                    self.price_mean + self.price_sd * loc,
                    self.price_sd * (SCALE_FLOOR + np.logaddexp(0.0, c)),
                ),
            )
            for a, mu, b, loc, c in outputs
        )
        return MarginalDay(
            features.day,
            features.keys,
            self.name,
            slots,
            (("neural", "neural"),) * len(slots),
        )

    def artifact_arrays(self):
        return {
            **self.parameters,
            "feature_names": np.asarray(FEATURES),
            "x_mean": self.x_mean,
            "x_sd": self.x_sd,
            "price_mean": np.array(self.price_mean),
            "price_sd": np.array(self.price_sd),
            "epoch_fit_nll": self.epoch_nll,
        }


def fit_neural(fit_days, fit_asof):
    """Fit only the supplied approved fit projection; the historical caller enforces the signed permit."""
    check_block(fit_days, "fit", fit_asof)
    if any(not isinstance(d, OffsetSnapshotDay) for d in fit_days):
        raise ValueError("Unregistered model projection")
    features = [feature_matrix(d.features) for d in fit_days]
    x = np.concatenate(features)
    y = np.concatenate([d.targets for d in fit_days])
    x_mean, x_sd = x.mean(axis=0), np.maximum(x.std(axis=0), SD_FLOOR)
    x = (x - x_mean) / x_sd
    price_mean, price_sd = float(y[:, 1].mean()), max(float(y[:, 1].std()), SD_FLOOR)
    periods = np.array([len(f) for f in features])
    first = np.r_[0, np.cumsum(periods)[:-1]]
    rows = [np.arange(start, start + n) for start, n in zip(first, periods)]
    day_weights = np.repeat(1 / periods, periods)
    rng = np.random.default_rng(SEED)
    params = initialize(rng)
    momentum = {k: np.zeros_like(v) for k, v in params.items()}
    velocity = {k: np.zeros_like(v) for k, v in params.items()}
    step = 0
    nll_by_epoch = []
    for _ in range(EPOCHS):
        order = rng.permutation(len(periods))
        for start in range(0, len(order), BATCH_DAYS):
            days = order[start : start + BATCH_DAYS]
            idx = np.concatenate([rows[j] for j in days])
            _, grad = loss_gradient(
                x[idx],
                y[idx],
                day_weights[idx] / len(days),
                params,
                price_mean,
                price_sd,
            )
            step += 1
            for k in params:
                momentum[k] = 0.9 * momentum[k] + 0.1 * grad[k]
                velocity[k] = 0.999 * velocity[k] + 0.001 * grad[k] ** 2
                params[k] -= (
                    0.001
                    * (momentum[k] / (1 - 0.9**step))
                    / (np.sqrt(velocity[k] / (1 - 0.999**step)) + 1e-8)
                )
        measured = negative_log_likelihood(
            forward(x, params)[0], y, price_mean, price_sd
        )[0]
        nll_by_epoch.append(float(measured @ day_weights / len(periods)))
    if not np.isfinite(nll_by_epoch).all():
        raise ValueError("Nonfinite neural fit")
    return NeuralReference(
        utc(fit_asof),
        params,
        x_mean,
        x_sd,
        price_mean,
        price_sd,
        np.array(nll_by_epoch),
    )
