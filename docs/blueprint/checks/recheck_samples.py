"""Phase 1 evidence only. Read exactly four bounded public responses, retain no data."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

LEDGER = Path(__file__).with_name("source-ledger.json")


def select_fields(sample_id, payload):
    if sample_id == "neso_late":
        rows = payload["result"]["records"]
        return [[r["_id"], r["Date"], r["Settlement_period"], r["Forecast_Timestamp"]] for r in rows]
    if sample_id == "neso_day":
        rows = payload["result"]["records"]
        key = next(r for r in rows if r["Settlement_period"] == 1)
        return [key["Datetime_GMT"], key["Date"], key["Settlement_period"], key["Capacity"],
                key["Incentive_forecast"], key["Forecast_Timestamp"]]
    rows = payload["data"]
    key = next(r for r in rows if r["settlementPeriod"] == 1)
    if sample_id == "elexon_prices":
        return [key["startTime"], key["settlementDate"], key["settlementPeriod"],
                key["systemBuyPrice"], key["systemSellPrice"], key["createdDateTime"],
                sorted(r["settlementPeriod"] for r in rows) == list(range(1, 49))]
    return [key["startTime"], key["settlementDate"], key["settlementPeriod"],
            key["fuelType"], key["generation"], key["publishTime"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-dir", type=Path, help="Use private <sample id>.json captures instead of contacting providers")
    args = parser.parse_args()
    expected = {
        "neso_late": [[i, "2018-04-17", i, "2018-04-19T08:05:35"] for i in range(1, 6)],
        "neso_day": ["2025-01-15T00:00:00", "2025-01-15", 1, 22052, 7867, "2025-01-14T08:49:37"],
        "elexon_prices": ["2025-01-15T00:00:00Z", "2025-01-15", 1, 77, 77, "2025-01-16T00:44:43Z", True],
        "elexon_wind": ["2025-01-15T00:00:00Z", "2025-01-15", 1, "WIND", 6462, "2025-01-15T00:30:00Z"]
    }
    ok = True
    for sample in json.loads(LEDGER.read_text())["samples"]:
        sample_id = sample["id"]
        try:
            if args.from_dir:
                raw = (args.from_dir / (sample_id + ".json")).read_bytes()
            else:
                with urlopen(sample["url"], timeout=12) as response:
                    raw = response.read(131073)
            if len(raw) > 131072:
                raise ValueError("response exceeds Phase 1 sample bound")
            payload = json.loads(raw)
            values = select_fields(sample_id, payload)
            result = "MATCH" if values == expected[sample_id] else "REVIEW_REVISION"
            print(json.dumps(dict(id=sample_id, checked_utc=datetime.now(timezone.utc).isoformat(),
                                  bytes=len(raw), body_sha256=hashlib.sha256(raw).hexdigest(),
                                  rows=len(payload["result"]["records"] if "result" in payload else payload["data"]),
                                  total=payload.get("result", {}).get("total"), fields=values, status=result)))
            ok &= result == "MATCH"
        except (URLError, TimeoutError, OSError, ValueError, KeyError, StopIteration) as exc:
            print(json.dumps(dict(id=sample_id, status="UNAVAILABLE_OR_SCHEMA", reason=str(exc))))
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
