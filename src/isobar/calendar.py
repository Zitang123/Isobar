"""GB settlement clock. Keys are UTC instants even on the repeated local hour."""

from datetime import date, datetime, time, timedelta, UTC
from functools import lru_cache
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")
STEP = timedelta(minutes=30)


def at(day, hour=0):
    return datetime.combine(day, time(hour), LONDON).astimezone(UTC)


@lru_cache(maxsize=2048)
def slots(day: date):
    start = at(day)
    count = (at(day + timedelta(days=1)) - start) // STEP
    return tuple(start + index * STEP for index in range(count))


def cutoff(day):
    return at(day - timedelta(days=1), 10)


def maturity(day):
    return at(day + timedelta(days=7), 12)


def instant(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("timezone required")
    return result.astimezone(UTC)
