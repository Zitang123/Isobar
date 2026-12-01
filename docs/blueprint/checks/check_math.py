"""Exact test oracles for the blueprint; no pipeline, model fits or market calls."""
from datetime import date, datetime, time, timedelta, timezone
from fractions import Fraction as F
from zoneinfo import ZoneInfo


def settle(contract_mw, actual_mw, price, contract_price=70):
    contracted, generated = F(contract_mw, 2), F(actual_mw, 2)
    if not (0 <= generated <= 50 and 0 <= contracted <= 50):
        raise ValueError("outside 100 MW portfolio bound")
    imbalance = generated - contracted
    return contracted, generated, imbalance, price * imbalance, contract_price * contracted + price * imbalance


def expected_shortfall(losses, alpha):
    ordered = sorted(losses, reverse=True)
    mass = len(ordered) * (1 - alpha)
    whole = int(mass)
    fraction = mass - whole
    total = sum(ordered[:whole]) + (fraction * ordered[whole] if fraction else 0)
    return total / mass


def check():
    cases = [
        ((75, 50, 200), (F(75, 2), 25, F(-25, 2), -2500, 125)),
        ((50, 75, 200), (25, F(75, 2), F(25, 2), 2500, 4250)),
        ((75, 75, 200), (F(75, 2), F(75, 2), 0, 0, 2625)),
        ((75, 50, -40), (F(75, 2), 25, F(-25, 2), 500, 3125)),
        ((50, 75, -40), (25, F(75, 2), F(25, 2), -500, 1250)),
        ((0, 100, 0), (0, 50, 50, 0, 0)),
        ((100, 0, 200), (50, 0, -50, -10000, -6500)),
    ]
    for args, expected in cases:
        assert settle(*args) == expected, args
    for c, g in [(-1, 10), (101, 10), (0, -1), (0, 101)]:
        try:
            settle(c, g, 70)
        except ValueError:
            continue
        raise AssertionError("unphysical value accepted")
    for losses, alpha, hand in [
        ([-30, -10, 5, 20], F(5, 8), 15),
        ([0, 0, 10, 10], F(3, 5), 10),
        ([-8, -4, -2, -1], F(3, 4), -1),
    ]:
        ru = min(z + sum(max(0, l - z) for l in losses) / (len(losses) * (1 - alpha)) for z in set(losses))
        assert expected_shortfall(losses, alpha) == hand == ru
    zone = ZoneInfo("Europe/London")
    for day, expected_n, cutoff_hour in [(date(2025, 3, 30), 46, 10),
                                         (date(2025, 10, 26), 50, 9),
                                         (date(2025, 1, 15), 48, 10)]:
        def utc_at(d, hour):
            return datetime.combine(d, time(hour), zone).astimezone(timezone.utc)
        start, end = utc_at(day, 0), utc_at(day + timedelta(days=1), 0)
        keys = [start + i * timedelta(minutes=30) for i in range(expected_n)]
        assert keys[-1] + timedelta(minutes=30) == end
        assert len(set(keys)) == expected_n and all(k.astimezone(zone).date() == day for k in keys)
        assert utc_at(day - timedelta(days=1), 10).hour == cutoff_hour
    # With K=P all feasible contracts have identical revenue at fixed generation.
    assert {settle(c, 32, 70)[-1] for c in range(101)} == {1120}
    print("PASS | 7 settlement oracles | 4 bound rejections | 3 fractional/tied/negative ES oracles | 3 DST calendars and cutoffs | 1 flat-objective identity")


if __name__ == "__main__":
    check()
