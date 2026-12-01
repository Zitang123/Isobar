"""Calibrate empirical CDFs, then couple their quantiles with historical PIT ranks."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta

import numpy as np

from .references import check_block, utc


def rng_for(seed, key, variable="common", model="common", index="common"):
    payload = json.dumps(
        [seed, str(key), variable, model, index], separators=(",", ":")
    ).encode()
    derived = int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")
    return np.random.Generator(np.random.PCG64(derived))


def randomized_pits(margins, targets, maps=None):
    raw = np.empty((len(margins.keys), 2))
    for i, (slot, key) in enumerate(zip(margins.slots, margins.keys)):
        for t, variable in enumerate(("G", "P")):
            lo, hi = slot[t].bounds(targets[i, t])
            if maps is not None:
                lo, hi = maps[t].forward([lo, hi])
            fraction = rng_for(
                1730, margins.day, variable, margins.model, int(key)
            ).random()
            raw[i, t] = lo + fraction * (hi - lo)
    return raw


@dataclass(frozen=True)
class PITMap:
    x: np.ndarray
    y: np.ndarray
    endpoint_counts: tuple

    @classmethod
    def fit(cls, pits):
        data = np.sort(np.ravel(pits))
        if not len(data) or np.any(~np.isfinite(data) | (data < 0) | (data > 1)):
            raise ValueError("empty or invalid PIT calibration sample")
        x, starts, counts = np.unique(data, return_index=True, return_counts=True)
        inside = (x > 0) & (x < 1)
        y = (starts + counts / 2) / len(data)
        return cls(
            np.r_[0.0, x[inside], 1.0],
            np.r_[0.0, y[inside], 1.0],
            (int(np.sum(data == 0)), int(np.sum(data == 1))),
        )

    def forward(self, u):
        return np.interp(u, self.x, self.y)

    def inverse(self, q):
        return np.interp(q, self.y, self.x)


@dataclass(frozen=True)
class DonorWindow:
    model: str
    dates: tuple
    pits: np.ndarray
    fallback: bool


@dataclass
class Calibration:
    model: str
    asof: object
    maps: tuple
    days: tuple
    keys: tuple
    pits: tuple

    @classmethod
    def fit(cls, model, days, asof):
        check_block(days, "calibration", asof)
        pits = tuple(
            randomized_pits(model.predict(d.features), d.targets) for d in days
        )
        flattened = np.concatenate(pits)
        maps = tuple(PITMap.fit(flattened[:, t]) for t in (0, 1))
        return cls(
            model.name,
            utc(asof),
            maps,
            tuple(d.day for d in days),
            tuple(d.features.keys for d in days),
            pits,
        )

    def windows(self, horizon):
        if horizon not in (46, 48, 50):
            raise ValueError("invalid delivery day length")
        candidates, exact = [], []
        for i, (day, keys, pits) in enumerate(zip(self.days, self.keys, self.pits)):
            if len(keys) < horizon:
                if i + 1 == len(self.days) or self.days[i + 1] != day + timedelta(
                    days=1
                ):
                    continue
                keys = np.concatenate([keys, self.keys[i + 1]])
                pits = np.concatenate([pits, self.pits[i + 1]])
            if len(keys) < horizon or np.any(np.diff(keys[:horizon]) != 1800):
                continue
            candidates.append((day, pits[:horizon]))
            if len(self.keys[i]) == horizon:
                exact.append(candidates[-1])
        fallback = len(exact) < 100
        selected = candidates if fallback else exact
        if len({d for d, _ in selected}) < 100:
            raise ValueError(
                f"fewer than 100 unique complete {horizon}-slot donor starts"
            )
        return DonorWindow(
            self.model,
            tuple(d for d, _ in selected),
            np.stack([p for _, p in selected]),
            fallback,
        )

    def artifact_arrays(self):
        result = {
            "keys": np.concatenate(self.keys),
            "pits": np.concatenate(self.pits),
            "offsets": np.cumsum([0] + [len(k) for k in self.keys]),
            "dates": np.asarray([d.isoformat() for d in self.days]),
        }
        for t, cal in enumerate(self.maps):
            result.update(
                {
                    f"map_x_{t}": cal.x,
                    f"map_y_{t}": cal.y,
                    f"endpoint_pile_{t}": np.asarray(cal.endpoint_counts),
                }
            )
        return result


@dataclass(frozen=True)
class ScenarioDay:
    values: np.ndarray
    weights: np.ndarray
    donor_indices: np.ndarray
    keys: np.ndarray
    fallback: bool


def couple(margins, calibration, bank, origin, seed=1731):
    if (
        margins.model != calibration.model
        or bank.model != margins.model
        or utc(origin) < calibration.asof
    ):
        raise ValueError("calibrator model or freeze origin mismatch")
    h = len(margins.keys)
    if bank.pits.shape != (len(bank.dates), h, 2) or len(set(bank.dates)) < 100:
        raise ValueError("donor bank shape/support mismatch")
    n = 1000
    rng = rng_for(seed, margins.day)
    sampled = rng.integers(len(bank.dates), size=n)
    order = rng.permutation(n)
    donor = bank.pits[sampled[order]]
    ranks = np.argsort(np.argsort(donor, axis=0, kind="stable"), axis=0, kind="stable")
    values = np.empty((n, h, 2))
    probabilities = (np.arange(n) + 0.5) / n
    for i, slot in enumerate(margins.slots):
        for t in (0, 1):
            support = slot[t].quantile(probabilities, calibration.maps[t])
            values[order, i, t] = support[ranks[:, i, t]]
    if not np.isfinite(values).all() or np.any(
        (values[:, :, 0] < 0) | (values[:, :, 0] > 50)
    ):
        raise ValueError("invalid forecast scenario values")
    return ScenarioDay(values, np.full(n, 1 / n), sampled, margins.keys, bank.fallback)
