"""Computational reviewer. Read only the approved model bundle and fitted validation output."""

import argparse
import calendar
import hashlib
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from scipy.special import expit
from scipy.stats import norm, t

ENTRY = "e531bb13daafadd74d76dafb62aad72fdbf323940eed9baef6261df7d2ce2bda"
LONDON = ZoneInfo("Europe/London")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def quantile(heads, cal, fitted, target, q):
    # Evaluate from saved network outputs and inverse calibration knots with SciPy's laws.
    x, y = cal[f"map_x_{target}"], cal[f"map_y_{target}"]
    a, mu, b, loc, c = heads
    u = np.interp(q, y, x)
    surv = np.interp(1 - q, 1 - y[::-1], 1 - x[::-1])
    if target == 0:
        mass, weight = expit(a), expit(-a)
        if q <= np.interp(mass, x, y):
            return 0.0
        if surv < 0.5 * weight:
            standard = norm.isf(surv / weight)
        else:
            standard = norm.ppf((u - mass) / weight)
        return np.exp(mu + (0.01 + np.logaddexp(0.0, b)) * standard)
    standard = t.ppf(u, 4) if u <= 0.5 else t.isf(surv, 4)
    return float(
        fitted["price_mean"]
        + fitted["price_sd"] * (loc + (0.01 + np.logaddexp(0.0, c)) * standard)
    )


def first_path(day, folder):
    with (
        np.load(folder / "fit.npz") as fit,
        np.load(folder / "calibration.npz") as cal,
        np.load(folder / (day["date"] + ".npz")) as saved,
    ):
        d = date.fromisoformat(day["date"])
        n = len(day["delivery_utc"])
        keys = [
            datetime.fromisoformat(s).astimezone(LONDON) for s in day["delivery_utc"]
        ]
        yphase = (
            2 * np.pi * (d.timetuple().tm_yday - 1) / (365 + calendar.isleap(d.year))
        )
        origin = datetime.combine(d - timedelta(days=1), time(10), LONDON)
        features = []
        for i, k in enumerate(keys):
            phase = 2 * np.pi * (k.hour * 2 + k.minute // 30) / 48
            features.append(
                [
                    day["signal_mw"][i] / 400,
                    np.sin(phase),
                    np.cos(phase),
                    np.sin(yphase),
                    np.cos(yphase),
                    float(d.weekday() >= 5),
                    (k.timestamp() - origin.timestamp()) / 3600,
                    k.minute,
                ]
            )
        values = (np.asarray(features) - fit["x_mean"]) / fit["x_sd"]
        for j in range(2):
            values = np.tanh(values @ fit[f"w{j}"] + fit[f"b{j}"])
        heads = values @ fit["w2"] + fit["b2"]
        offsets = cal["offsets"]
        starts = offsets[:-1][np.diff(offsets) == n]
        if len(starts) < 100:
            raise ValueError(
                "first archived validation day requires a different registered donor method"
            )
        # Rebuild the PCG64 seed from the published tuple rather than invoking the path constructor.
        payload = json.dumps(
            [1731, day["date"], "common", "common", "common"], separators=(",", ":")
        ).encode()
        seed = int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")
        rng = np.random.Generator(np.random.PCG64(seed))
        draws = rng.integers(len(starts), size=1000)
        order = rng.permutation(1000)
        np.testing.assert_array_equal(draws, saved["donor_indices"])
        pos = int(np.flatnonzero(order == 0)[0])
        pits = cal["pits"]
        path = saved["paths"][0]
        quantiles = saved["quantiles"]
        levels = saved["levels"]
        for i in range(n):
            for target in range(2):
                column = pits[starts[draws[order]] + i, target]
                rank = np.sum(column < column[pos]) + np.sum(
                    column[:pos] == column[pos]
                )
                actual = quantile(heads[i], cal, fit, target, (0.5 + rank) / 1000)
                np.testing.assert_allclose(
                    actual, path[i, target], rtol=1e-10, atol=1e-10
                )
                for j, q in enumerate(levels):
                    np.testing.assert_allclose(
                        quantile(heads[i], cal, fit, target, q),
                        quantiles[i, target, j],
                        rtol=1e-10,
                        atol=1e-10,
                    )
        return n * 2, n * 2 * len(levels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    a = parser.parse_args()
    public = Path(__file__).parent
    if sha(public / "entry.json") != ENTRY:
        raise ValueError("entry mismatch")
    ent = json.loads((public / "entry.json").read_bytes())
    if set(f.name for f in a.bundle.iterdir()) != {
        "permit.json",
        "fit.json",
        "calibration.json",
        "validation.json",
    }:
        raise ValueError("unexpected bundle files")
    for role in ent["allowed_splits"]:
        if sha(a.bundle / (role + ".json")) != ent["projection_sha256"][role]:
            raise ValueError("projection mismatch")
    m = json.loads((a.output / "manifest.json").read_bytes())
    hashes = m["sha256"]
    for name, expected in hashes.items():
        if Path(name).name != name or sha(a.output / name) != expected:
            raise ValueError("scientific output differs")
    val = json.loads((a.bundle / "validation.json").read_bytes())
    report = json.loads((a.output / "validation.json").read_bytes())
    assert all(r["split"] == "validation" for r in val)
    assert report["entry_sha256"] == ENTRY and report["test_outcomes_scored"] == 0
    checked, qs = first_path(val[0], a.output)
    stats = {g: [] for g in ("combined", "offset_0", "offset_30")}
    for d in val:
        target = np.asarray(d["targets"])
        with np.load(a.output / (d["date"] + ".npz")) as z:
            sc = np.sort(z["paths"], axis=0)
            n = len(sc)
            ix = np.arange(n, dtype=float)
            empirical = (
                np.abs(sc - target).mean(axis=0)
                - np.einsum("s,sht->ht", 2 * ix + 1 - n, sc) / n**2
            )
            qs7 = z["quantiles"]
            levels = z["levels"]
            delta = target[:, :, None] - qs7
            pin = np.maximum(levels * delta, (levels - 1) * delta).mean(axis=2)
            coverage = (qs7[:, :, 0] <= target) & (target <= qs7[:, :, -1])
            for g, mask in zip(
                stats,
                (
                    np.ones(len(target), bool),
                    np.asarray(d["offset_minutes"]) == 0,
                    np.asarray(d["offset_minutes"]) == 30,
                ),
                strict=True,
            ):
                stats[g].append(
                    np.stack(
                        [
                            empirical[mask].mean(axis=0),
                            pin[mask].mean(axis=0),
                            coverage[mask].mean(axis=0),
                        ]
                    )
                )
    for g, x in stats.items():
        for i, metric in enumerate(("crps", "pinball", "coverage_0.90")):
            for j, label in enumerate(("G", "P")):
                expected = report["offsets_equal_day"][g][label][metric]["estimate"]
                np.testing.assert_allclose(
                    np.mean(x, axis=0)[i, j], expected, rtol=1e-10, atol=1e-10
                )
    artifact_hash = hashlib.sha256(
        json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    print(
        json.dumps(
            {
                "artifact_files": len(hashes),
                "artifact_map_sha256": artifact_hash,
                "fit": hashes["fit.npz"],
                "calibration": hashes["calibration.npz"],
                "validation": hashes["validation.json"],
                "independent_neural_trajectory_values": checked,
                "independent_analytic_quantiles": qs,
                "independent_marginal_aggregates": 18,
                "validation_periods": sum(len(d["targets"]) for d in val),
                "test_rows_read": 0,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
