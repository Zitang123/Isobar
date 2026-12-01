"""Origin-safe slot joins, lag age and an outcome-blind projection for split selection."""

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from .calendar import LONDON, cutoff, maturity, slots
from .catalog import normalize
from .freeze import DayMask


@dataclass(frozen=True)
class Lag:
    variable: str
    delivery: object
    available: object
    value: object
    parents: tuple
    ordinary_day: bool


def matching_lag(history, t, origin, variable):
    wall = t.astimezone(LONDON)
    possibles = []
    for item in history:
        when = item.delivery.astimezone(LONDON)
        age_days = (wall.date() - when.date()).days
        if (
            item.variable != variable
            or not item.parents
            or item.available > origin
            or item.delivery + timedelta(minutes=30) > item.available
            or not 1 <= age_days <= 14
            or (when.hour, when.minute) != (wall.hour, wall.minute)
        ):
            continue
        same_fold = when.fold == wall.fold
        if not same_fold and not item.ordinary_day:
            continue
        possibles.append((same_fold, when.date(), item.available, item.delivery, item))
    if not possibles:
        raise ValueError("missing_origin_safe_lag_" + variable)
    top = max(v[:4] for v in possibles)
    tied = [v[-1] for v in possibles if v[:4] == top]
    if len({z.value for z in tied}) != 1:
        raise ValueError("conflicting_lag_" + variable)
    return tied[0]


def evaluate_day(day, cat, scopes, snapshot, lag_bank):
    """Auditor only. Output mask separately from restricted day values.

    lag_bank consists of already-vintaged G (national scaled MWh) and P, with
    their own contemporaneously eligible denominator and independent parent hashes.
    """
    origin = cutoff(day)
    deadline = maturity(day)
    accepted = []
    rejects = Counter()
    rejections = {}
    model_rows = []
    earliest_history = None
    latest_label = None
    for t in slots(day):
        definitions = [
            ("forecast", "F", origin),
            ("forecast", "Q", origin),
            ("wind", "A", deadline),
            ("price", "P", deadline),
        ]
        selected = [
            cat.select(s, v, t, b, snapshot=snapshot) for s, v, b in definitions
        ]
        problems = set().union(*(sel.reasons for sel in selected))
        lags = []
        for variable in ("G", "P"):
            try:
                lags.append(matching_lag(lag_bank, t, origin, variable))
            except ValueError as error:
                problems.add(str(error))
        if not any(sel.record is None for sel in selected[:3]):
            f, q, a = (sel.record for sel in selected[:3])
            populations = (f.population, q.population, a.population)
            mapping = [s for s in scopes if s.covers(day, populations)]
            if len(mapping) != 1:
                problems.add("incompatible_population")
            try:
                basis, g = normalize(f.value, q.value, a.value)
            except ValueError as error:
                problems.add(str(error))
        if problems:
            rejects.update(problems)
            rejections[t.isoformat()] = sorted(problems)
            continue
        accepted.append(t)
        target_releases = [s.available for s in selected[2:]]
        latest_label = max(
            [*target_releases] + ([latest_label] if latest_label else [])
        )
        history_end = min(
            cat.histories[(s, v, t)].through for s, v, _ in definitions[2:]
        )
        earliest_history = (
            min(earliest_history, history_end) if earliest_history else history_end
        )
        model_rows.append(
            dict(
                utc=t.isoformat(),
                basis_mwh=float(basis),
                targets=[float(g), float(selected[3].record.value)],
                lags=[float(x.value) for x in lags],
                lag_delivery_utc=[x.delivery.isoformat() for x in lags],
                feature_available_utc=max(
                    [s.available for s in selected[:2]] + [x.available for x in lags]
                ).isoformat(),
                target_available_utc=[x.isoformat() for x in target_releases],
                parents=sorted(
                    {p for s in selected for p in s.parents}
                    | {mapping[0].evidence_sha}
                    | {p for x in lags for p in x.parents}
                ),
            )
        )
    return (
        DayMask(day, tuple(accepted), latest_label, earliest_history),
        model_rows,
        dict(rejects),
        rejections,
    )


def day_projection(day, split, rows):
    if split not in ("fit", "calibration", "validation"):
        raise ValueError("modeller projection forbids test and guard outcomes")
    if [r["utc"] for r in rows] != [t.isoformat() for t in slots(day)]:
        raise ValueError("incomplete or disordered day")
    result = dict(
        date=day.isoformat(), split=split, delivery_utc=[r["utc"] for r in rows]
    )
    for col in (
        "basis_mwh",
        "targets",
        "lags",
        "lag_delivery_utc",
        "feature_available_utc",
        "target_available_utc",
    ):
        result[col] = [r[col] for r in rows]
    return result


def build_lag_bank(cat, scopes, day, snapshot):
    """Construct only lags already published at the new origin, including prior test dates.

    The lag wind denominator is the matching prior slot's day-ahead capacity, known
    at its original origin. Wind/price observations use their latest provable version
    by the current origin. No D+7 label is substituted into a historical feature.
    """
    origin = cutoff(day)
    bank = []
    for age in range(1, 15):
        prev = day - timedelta(days=age)
        for key in slots(prev):
            if key + timedelta(minutes=30) > origin:
                continue
            p = cat.select("price", "P", key, origin, snapshot=snapshot)
            ordinary = len(slots(prev)) == 48
            if p.record:
                bank.append(
                    Lag("P", key, p.available, p.record.value, p.parents, ordinary)
                )
            a = cat.select("wind", "A", key, origin, snapshot=snapshot)
            q = cat.select("forecast", "Q", key, cutoff(prev), snapshot=snapshot)
            f = cat.select("forecast", "F", key, cutoff(prev), snapshot=snapshot)
            if not all(item.record for item in (a, q, f)):
                continue
            pops = (f.record.population, q.record.population, a.record.population)
            mapping = [s for s in scopes if s.covers(prev, pops)]
            if len(mapping) != 1:
                continue
            try:
                _, energy = normalize(f.record.value, q.record.value, a.record.value)
            except ValueError:
                continue
            bank.append(
                Lag(
                    "G",
                    key,
                    max(a.available, q.available, f.available),
                    energy,
                    tuple(
                        sorted(
                            set(
                                a.parents
                                + q.parents
                                + f.parents
                                + (mapping[0].evidence_sha,)
                            )
                        )
                    ),
                    ordinary,
                )
            )
    return bank
