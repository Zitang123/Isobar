"""Publish aggregate predictor diagnostics on verified private forecast commitments."""
import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

from replay_check import sha


def describe(values):
    return {"min": min(values), "median": median(values), "max": max(values), "mean": mean(values)}


def summary(folder):
    manifest = json.loads((folder / "manifest.json").read_bytes())

    def read(filename):
        path = folder / filename
        if sha(path) != manifest["files_sha256"][filename]:
            raise ValueError("Forecast table altered")
        with path.open() as handle:
            return [json.loads(line) for line in handle]

    decisions, scenarios, fronts = [read(s) for s in ("decisions.jsonl", "scenarios.jsonl", "frontiers.jsonl")]
    dates = [x["date"] for x in decisions]
    if dates != sorted(set(dates)) or any(dates != [x["date"] for x in table] for table in (scenarios, fronts)):
        raise ValueError("Forecast dates differ")
    output = {"freeze": manifest, "models": {}, "slots_per_day": dict(Counter(len(x["keys"]) for x in decisions))}
    for model in ("windfor_residual", "neural"):
        metadata = [s["models"][model] for s in scenarios]
        item = {
            "eligible_donor_starts": describe([r["eligible_donors"] for r in metadata]),
            "distinct_drawn_donor_starts": describe([r["drawn_donors"] for r in metadata]),
            "dst_fallback_days": sum(r["dst_fallback"] for r in metadata),
            "share_drawn_outside_origin_calendar_quarter": mean(r["share_drawn_outside_origin_calendar_quarter"] for r in metadata),
            "worst_five_percent_primary": {k: describe([r["primary_worst_tail_donors"][k] for r in metadata])
                                          for k in ("distinct", "largest_share", "effective")},
            "by_strike": {},
        }
        for k in ("50", "70", "90"):
            groups = [f["models"][model][k] for f in fronts]
            item["by_strike"][k] = {
                "nondominated_choices_per_day": describe([len(g["nondominated_hedge_pct"]) for g in groups]),
                "selected_hedge_pct": {w: describe([d["models"][model][k][w]["hedge_pct"] for d in decisions])
                                       for w in ("0.00", "0.10", "0.25", "0.50", "1.00")},
            }
        output["models"][model] = item
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("validation", "test", "output"):
        p.add_argument("--" + arg, type=Path, required=True)
    args = p.parse_args()
    aggregates = {s: summary(getattr(args, s)) for s in ("validation", "test")}
    with args.output.open("x") as handle:
        json.dump(aggregates, handle, indent=2, sort_keys=True)
        handle.write("\n")
