"""Lossless source-specific interpretation. Subscript ordering is never a vintage."""

from dataclasses import dataclass
from datetime import date, datetime, UTC
from decimal import Decimal
import json

from .calendar import LONDON, instant, slots


@dataclass(frozen=True)
class Record:
    variable: str
    source: str
    delivery: datetime
    day: date
    period: int
    fold: int
    value: Decimal
    units: str
    issue_literal: str | None
    issue_utc: datetime | None
    release: datetime | None
    revision: datetime | None
    retrieved: datetime
    vintage_id: str
    raw_sha: str
    population: str
    release_basis: str | None


def number(x):
    if isinstance(x, bool) or x is None:
        raise ValueError("missing/non-numeric value")
    v = Decimal(str(x))
    if not v.is_finite():
        raise ValueError("nonfinite value")
    return v


def rows(spec, body):
    obj = json.loads(body, parse_float=Decimal)
    if spec["dataset"] == "forecast":
        if obj.get("success") is not True:
            raise ValueError("unsuccessful datastore response")
        return obj["result"]["records"]
    data = obj.get("data", obj) if isinstance(obj, dict) else obj
    return [data] if isinstance(data, dict) else data


def decode(spec, entry, body):
    """Yield (row index, records, reasons); retain rejected raw and all other rows."""
    from .acquire import sha

    if sha(body) != entry["body_sha256"]:
        raise ValueError("source parent hash mismatch")
    retrieved = instant(entry["retrieved_utc"])
    for ix, row in enumerate(rows(spec, body)):
        try:
            kind = spec["dataset"]
            if kind == "forecast":
                # Schema explicitly labels delivery GMT. No timezone is asserted for a bare issue.
                delivery = datetime.fromisoformat(row["Datetime_GMT"])
                delivery = (
                    delivery.replace(tzinfo=UTC)
                    if delivery.tzinfo is None
                    else delivery.astimezone(UTC)
                )
                day = date.fromisoformat(row["Date"])
                sp = int(row["Settlement_period"])
                issue = row["Forecast_Timestamp"]
                parsed = datetime.fromisoformat(issue)
                issue_utc = parsed.astimezone(UTC) if parsed.tzinfo else None
                items = [
                    ("F", row["Incentive_forecast"], "MW"),
                    ("Q", row["Capacity"], "MW"),
                ]
                population = "neso-national-incentive"
                release = revision = basis = None
            else:
                delivery = instant(row["startTime"])
                day = delivery.astimezone(LONDON).date()
                if row.get("settlementDate", str(day)) != str(day):
                    raise ValueError("conflicting settlement date")
                sp = (
                    int(row["settlementPeriod"])
                    if "settlementPeriod" in row
                    else slots(day).index(delivery) + 1
                )
                issue = issue_utc = None
                release = (
                    instant(row["publishTime"]) if row.get("publishTime") else None
                )
                basis = "provider_publishTime" if release else None
                revision = (
                    instant(row["createdDateTime"])
                    if row.get("createdDateTime")
                    else None
                )
                if kind in ("price", "price-summary"):
                    if number(row["systemSellPrice"]) != number(row["systemBuyPrice"]):
                        raise ValueError("conflicting price aliases")
                    items = [("P", row["systemBuyPrice"], "GBP/MWh")]
                    population = "gb-indicative-cashout"
                else:
                    if kind == "wind" and row["fuelType"] != "WIND":
                        raise ValueError("unexpected fuel")
                    variable, population = (
                        ("A", "elexon-fuelhh-wind")
                        if kind == "wind"
                        else ("X", "elexon-windfor")
                    )
                    items = [(variable, row["generation"], "MW")]
            if sp < 1 or sp > len(slots(day)) or slots(day)[sp - 1] != delivery:
                raise ValueError("conflicting settlement period")
            version = str(
                row.get(
                    "_id", row.get("publishTime", row.get("createdDateTime", "unknown"))
                )
            )
            records = [
                Record(
                    v,
                    spec["dataset"],
                    delivery,
                    day,
                    sp,
                    delivery.astimezone(LONDON).fold,
                    number(val),
                    unit,
                    issue,
                    issue_utc,
                    release,
                    revision,
                    retrieved,
                    version,
                    entry["body_sha256"],
                    population,
                    basis,
                )
                for v, val, unit in items
            ]
            yield ix, records, []
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            yield ix, [], [str(exc)]
