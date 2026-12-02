"""Phase 4 contracting decisions on paired, uncapped-generation scenarios."""

import numpy as np

STRIKES = (50, 70, 90)
RISK_WEIGHTS = (0.0, 0.10, 0.25, 0.50, 1.0)
HEDGE = np.arange(101, dtype=np.float64) / 100
TAIL = 0.05


def basis_mwh(signal_mw):
    signal = np.asarray(signal_mw, dtype=float)
    if signal.ndim != 1 or not len(signal) or not np.isfinite(signal).all():
        raise ValueError("A finite half-hourly WINDFOR vector is required")
    return np.clip(signal / 400.0, 0, 50)


def fixed_contracts(basis):
    return {"none": np.zeros_like(basis), "constant": np.full_like(basis, 25.0), "full": basis.copy()}


def cashflows(generation, prices, contract, strike):
    """Signed total and cash-out in GBP for one day or many paired paths."""
    g, p, c = (np.asarray(x, dtype=float) for x in (generation, prices, contract))
    if (g.shape != p.shape or g.ndim not in (1, 2) or c.shape != (g.shape[-1],)
            or len(c) == 0 or not all(np.isfinite(x).all() for x in (g, p, c, strike))
            or np.any(g < 0) or np.any((c < 0) | (c > 50))):
        raise ValueError("Invalid aligned generation, price or contract")
    cashout = np.sum(p * (g - c), axis=-1)
    return strike * np.sum(c) + cashout, cashout


def probability_weights(weights, n):
    w = np.asarray(weights, dtype=float)
    if (n == 0 or w.shape != (n,) or not np.isfinite(w).all() or (w < 0).any()
            or not np.isclose(w.sum(), 1.0, atol=1e-12, rtol=0)):
        raise ValueError("Scenario probabilities must sum to one")
    return w / w.sum()


def risk(revenues, weights):
    """Mean revenue, VaR95(loss) and ES95(loss), one row per decision.

    VaR is the smallest loss whose CDF reaches .95. ES includes exactly .05
    mass, including a partial boundary atom when needed.
    """
    r = np.atleast_2d(np.asarray(revenues, dtype=float))
    if r.ndim != 2 or not np.isfinite(r).all():
        raise ValueError("Finite daily revenues required")
    w = probability_weights(weights, r.shape[1])
    if np.all(w == w[0]):
        # Use integer ranks for 1/20 to avoid floating-point off-by-one ranks.
        n = len(w)
        full, remainder = divmod(n, 20)
        threshold_pos = n - full - 1
        losses = np.partition(-r, threshold_pos, axis=1)
        var = losses[:, threshold_pos]
        es = (20 * losses[:, threshold_pos + 1 :].sum(axis=1) + remainder * var) / n
        return r.mean(axis=1), var, es
    sorted_idx = np.argsort(-r, axis=1, kind="stable")
    losses = np.take_along_axis(-r, sorted_idx, axis=1)
    ordered = w[sorted_idx]
    # Compare lower-tail CDF to 95% at machine precision for exact discrete probabilities.
    var_index = (np.cumsum(ordered, axis=1) < (0.95 - 8 * np.finfo(float).eps)).sum(axis=1)
    var = losses[np.arange(len(r)), var_index]
    # Rockafellar-Uryasev threshold identity integrates the boundary mass exactly.
    es = var + np.sum(ordered * np.maximum(losses - var[:, None], 0.0), axis=1) / TAIL
    return np.sum(r * w, axis=1), var, es


def nondominated(mean, es):
    """Keep distinct hedge choices tied on both coordinates."""
    dominance = ((mean[:, None] >= mean) & (es[:, None] <= es)
                 & ((mean[:, None] > mean) | (es[:, None] < es)))
    return np.flatnonzero(~dominance.any(axis=0))


def optimise(paths, weights, basis, strike):
    paths = np.asarray(paths, dtype=float)
    b = np.asarray(basis, dtype=float)
    if (paths.ndim != 3 or paths.shape[1:] != (len(b), 2) or b.ndim != 1
            or not len(b) or not np.isfinite(paths).all() or np.any(paths[:, :, 0] < 0)
            or not np.isfinite(b).all() or np.any((b < 0) | (b > 50))
            or not np.isfinite(strike)):
        raise ValueError("Invalid paired scenarios or basis")
    g, p = paths[:, :, 0], paths[:, :, 1]
    intercept = np.sum(g * p, axis=1)
    slope = np.sum(b * (strike - p), axis=1)
    revenues = intercept + HEDGE[:, None] * slope
    mean, var, es = risk(revenues, weights)
    selected = {}
    for weight in RISK_WEIGHTS:
        utility = mean - weight * es
        best = utility.max()
        # Account only for sub-penny FP roundoff at the inclusive one-penny boundary.
        tol = 0.01 + 4 * np.spacing(max(1.0, abs(best)))
        idx = int(np.flatnonzero(best - utility <= tol)[0])
        selected[f"{weight:.2f}"] = {
            "hedge_pct": idx, "contract": (b * HEDGE[idx]).tolist(),
            "mean_revenue": float(mean[idx]), "var_loss": float(var[idx]),
            "es_loss": float(es[idx]), "utility": float(utility[idx]),
        }
    return selected, nondominated(mean, es), mean, es, revenues


def tail_donors(revenues, weights, donors):
    """Donor concentration with equal proportional treatment of tied tail losses."""
    loss = -np.asarray(revenues, dtype=float)
    w = probability_weights(weights, len(loss))
    _, var, _ = risk(-loss, w)
    tail = w * (loss > var[0])
    tied = loss == var[0]
    if tied.any():
        tail[tied] = w[tied] * np.clip((TAIL - tail.sum()) / w[tied].sum(), 0, 1)
    if not np.isclose(tail.sum(), TAIL, rtol=0, atol=1e-12):
        raise ValueError("Tail weights do not cover 5%")
    mass = np.bincount(donors, weights=tail) / TAIL
    return {"distinct": int(np.sum(mass > 1e-12)), "largest_share": float(max(mass)),
            "effective": float(1 / np.sum(mass * mass))}
