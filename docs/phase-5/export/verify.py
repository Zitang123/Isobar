"""Validate the replay catalogue, full resource graph, declared types and release boundary."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from research_sources import REV, verify_research_sources

SHA = re.compile(r"^[0-9a-f]{64}$")
STRIKES = {"50", "70", "90"}
WEIGHTS = {"0.00", "0.10", "0.25", "0.50", "1.00"}
MODELS = {"none", "windfor_residual", "neural", "constant", "full"}


def check(truth, reason):
    if not truth:
        raise ValueError(reason)


def safe_path(root, rel):
    candidate = Path(rel)
    check(
        not candidate.is_absolute()
        and ".." not in candidate.parts
        and str(candidate) == rel,
        "Invalid resource path",
    )
    p = (root / candidate).resolve()
    check(
        p.is_relative_to(root) and (root / candidate).is_file(),
        "Missing resource or symlink escape",
    )
    return p


def read_raw(path):
    def reject_constant(value):
        raise ValueError(f"Invalid JSON numeric constant: {value}")

    def number(value):
        result = float(value)
        check(math.isfinite(result), "Nonfinite numeric field")
        return result

    return json.loads(
        path.read_bytes(), parse_float=number, parse_constant=reject_constant
    )


def exact_keys(record, fields):
    check(
        isinstance(record, dict) and set(record) == set(fields.split()),
        "Unexpected field set in typed replay artifact",
    )


def verify_bundle(directory, access):
    root = directory.resolve()
    visited = {"release.json"}
    parent_fields = "run_id study_revision methodology snapshot_utc predictors_sha256"
    release = read_raw(safe_path(root, "release.json"))

    def resource(descriptor):
        path = safe_path(root, descriptor["path"])
        check(
            SHA.fullmatch(descriptor["sha256"])
            and hashlib.sha256(path.read_bytes()).hexdigest() == descriptor["sha256"],
            f"ARTIFACT_HASH_MISMATCH: {path.name}",
        )
        if "bytes" in descriptor:
            check(
                type(descriptor["bytes"]) is int
                and path.stat().st_size == descriptor["bytes"],
                "Size discrepancy",
            )
        visited.add(descriptor["path"])
        return read_raw(path)

    check(
        set(release) == {"manifest", "sha256"}
        and release["manifest"] == "v1/manifest.json",
        "Unknown root",
    )
    catalogue = resource({"path": release["manifest"], "sha256": release["sha256"]})
    check(
        catalogue["schema"] == "isobar.catalog/1"
        and catalogue["modes"] == [access]
        and len(catalogue["runs"]) == 1,
        "Unsupported catalogue or access mode",
    )
    entry = catalogue["runs"][0]
    run = entry["run_id"]
    prefix = f"v1/runs/{run}/"
    check(
        entry["index"]["path"] == prefix + "index.json", "Unexpected run index location"
    )
    idx = resource(entry["index"])
    check(
        idx["schema"] == "isobar.replay/1"
        and idx["access"] == access
        and idx["status"] == "archived"
        and idx["run_id"] == run,
        "Index scope differs",
    )
    check(
        idx["study_revision"] == REV, "Unknown study revision"
    )
    eligible = idx["eligible_dates"]
    check(
        len(eligible) == 365 and eligible == sorted(set(eligible)),
        "Invalid signed calendar",
    )
    dates = [r["date"] for r in idx["dates"]]
    check(
        dates == sorted(set(dates))
        and set(dates).issubset(eligible)
        and idx["default_date"] in dates,
        "Invalid prepared case catalogue",
    )
    proofs = resource(idx["provenance"])
    check(
        idx["provenance"]["path"]
        == prefix + "evidence/" + idx["provenance"]["sha256"] + ".json"
        and proofs["schema"] == "isobar.evidence/1"
        and proofs["run_id"] == run
        and proofs["study_revision"] == idx["study_revision"],
        "Invalid evidence resource",
    )
    verify_research_sources(proofs["sources"])
    for src in proofs["sources"]:
        check(
            src["url"].startswith("https://")
            and src["attribution"]
            and SHA.fullmatch(src["sha256"]),
            "Missing provenance",
        )
    check(
        idx["benchmarks"]["path"] == prefix + "metrics.json",
        "Unexpected metrics location",
    )
    bench = resource(idx["benchmarks"])
    check(
        bench["schema"] == "isobar.metrics/1"
        and bench["evidence_class"] == "realised_historical_aggregate"
        and bench["run_id"] == run
        and bench["study_revision"] == idx["study_revision"],
        "Wrong benchmark scope",
    )
    check(
        bench["days"] == 365
        and bench["slots"] == 17520
        and bench["tail_days"] == 18.25
        and bench["excluded_days"] == 0
        and {p["id"] for p in bench["policies"]} == MODELS
        and len(bench["validation"]["scores"]) == 18
        and bench["status"] == "inconclusive",
        "Incomplete research summary",
    )
    check(
        bench["primary"]["low"] < 0 < bench["primary"]["high"]
        and math.isclose(
            bench["primary"]["difference"], 874.8283747736132, rel_tol=0, abs_tol=1e-8
        ),
        "Primary evidence changed",
    )
    slot_count = paths = grids = 0
    for item in idx["dates"]:
        check(
            item["artifact"]["path"] == prefix + "days/" + item["date"] + ".json",
            "Wrong origin artifact",
        )
        d = resource(item["artifact"])
        exact_keys(
            d,
            parent_fields
            + " schema date cutoff_utc model scope evidence_class decision scenario_summary "
            "asof_proof sources assumptions quantile_method periods basis_access scenarios",
        )
        exact_keys(d["scenario_summary"], "eligible_donors drawn_donors dst_fallback")
        exact_keys(
            d["sources"],
            "scenario_sha256 decisions_sha256 frontiers_sha256 scenarios_file_sha256 predictors_sha256",
        )
        exact_keys(
            d["asof_proof"],
            "source published_no_later_than_cutoff earliest_publish_utc latest_publish_utc "
            "native_to_delivery_offset_minutes asof_snapshot_utc",
        )
        exact_keys(
            d["assumptions"],
            "national_share generation basis strikes_gbp_mwh risk_weights tail_mass",
        )
        check(
            d["run_id"] == run
            and d["study_revision"] == idx["study_revision"]
            and d["schema"] == "isobar.day/1"
            and d["date"] == item["date"]
            and d["cutoff_utc"] == item["cutoff_utc"]
            and d["evidence_class"] == "simulated_forecast"
            and d["model"] == "windfor_residual",
            "Invalid case identity",
        )
        check(
            all(SHA.fullmatch(h) for h in d["sources"].values()),
            "Incomplete source commitments",
        )
        h = len(d["periods"])
        day = date.fromisoformat(d["date"])
        tz = ZoneInfo("Europe/London")
        start = datetime.combine(day, datetime.min.time(), tz)
        end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tz)
        check(
            h == item["periods"] == (end.timestamp() - start.timestamp()) / 1800,
            "DST day length mismatch",
        )
        expected_cutoff = datetime.combine(
            day - timedelta(days=1), datetime.min.time(), tz
        ).replace(hour=10)
        check(
            datetime.fromisoformat(d["cutoff_utc"]) == expected_cutoff,
            "Cutoff differs from registered origin",
        )
        check(
            datetime.fromisoformat(d["asof_proof"]["latest_publish_utc"])
            <= expected_cutoff,
            "Historical availability failed",
        )
        check(
            d["basis_access"] == ("restricted" if access == "public" else "local"),
            "Basis disclosure mismatch",
        )
        for i, p in enumerate(d["periods"]):
            exact_keys(p, "utc local sp basis_mwh generation price")
            exact_keys(p["generation"], "p10 p50 p90 cdf")
            exact_keys(p["price"], "p10 p50 p90 negative_paths")
            for pair in p["generation"]["cdf"]:
                exact_keys(pair, "q value")
            check(
                p["sp"] == i + 1
                and datetime.fromisoformat(p["utc"]).timestamp()
                == start.timestamp() + 1800 * i
                and p["local"]
                == datetime.fromisoformat(p["utc"]).astimezone(tz).strftime("%H:%M %Z"),
                "Delivery key differs",
            )
            check(
                p["basis_mwh"] is None
                if access == "public"
                else 0 <= p["basis_mwh"] <= 50,
                "Invalid basis scope",
            )
            g = p["generation"]
            price = p["price"]
            check(
                0 <= g["p10"] <= g["p50"] <= g["p90"]
                and price["p10"] <= price["p50"] <= price["p90"],
                "Nonmonotone quantiles",
            )
            samples = [(c["q"], c["value"]) for c in g["cdf"]]
            check(
                len(samples) == 21
                and all(
                    a[0] < b[0] and a[1] <= b[1] for a, b in zip(samples, samples[1:])
                ),
                "Invalid finite CDF samples",
            )
            check(
                all(
                    dict(samples)[q] == g[k]
                    for q, k in ((0.1, "p10"), (0.5, "p50"), (0.9, "p90"))
                ),
                "Quantile view mismatch",
            )
            check(
                type(price["negative_paths"]) is int
                and 0 <= price["negative_paths"] <= 1000,
                "Invalid probability evidence",
            )
        slot_count += h
        check(set(d["decision"]) == STRIKES, "Wrong strikes")
        for bundle in d["decision"].values():
            exact_keys(bundle, "grid choice")
            grid = bundle["grid"]
            for point in grid:
                exact_keys(point, "hedge_pct mean_revenue es_loss efficient")
            check(
                [g["hedge_pct"] for g in grid] == list(range(101))
                and all(type(g["efficient"]) is bool for g in grid),
                "Incomplete grid",
            )
            check(
                all(
                    math.isfinite(g["mean_revenue"]) and math.isfinite(g["es_loss"])
                    for g in grid
                ),
                "Invalid grid values",
            )
            check(set(bundle["choice"]) == WEIGHTS, "Wrong registered risk weights")
            for w, pick in bundle["choice"].items():
                exact_keys(pick, "hedge_pct mean_revenue var_loss es_loss utility")
                g = grid[pick["hedge_pct"]]
                check(
                    g["mean_revenue"] == pick["mean_revenue"]
                    and g["es_loss"] == pick["es_loss"]
                    and math.isclose(
                        g["mean_revenue"] - float(w) * g["es_loss"],
                        pick["utility"],
                        rel_tol=1e-12,
                    ),
                    "Selected decision diverged from grid",
                )
            grids += len(grid)
        scenarios = d["scenarios"]
        check(
            scenarios["count"] == 1000 and scenarios["access"] == d["basis_access"],
            "Scenario scope mismatch",
        )
        exact_keys(scenarios, "count access paths counterexample")
        samples = scenarios["paths"]
        if access == "public":
            check(
                samples == [] and scenarios["counterexample"] is None,
                "Individual trajectory entered public archive",
            )
        else:
            check(
                samples and len({x["id"] for x in samples}) == len(samples),
                "Missing or repeated paths",
            )
            for path in samples:
                g, p = path["generation_mwh"], path["price_gbp_mwh"]
                check(
                    len(g) == len(p) == h and all(v >= 0 for v in g),
                    "Wrong path length or energy",
                )
                check(
                    set(path["settlements"]) == STRIKES,
                    "Missing path settlement strike",
                )
                for k, weights in path["settlements"].items():
                    check(set(weights) == WEIGHTS, "Missing risk choice")
                    for w, cash in weights.items():
                        vol = cash["contract_mwh"]
                        for j, (c, net, imb, total) in enumerate(
                            zip(
                                vol,
                                cash["imbalance_mwh"],
                                cash["cashout_gbp"],
                                cash["revenue_gbp"],
                                strict=True,
                            )
                        ):
                            pct = d["decision"][k]["choice"][w]["hedge_pct"]
                            check(
                                math.isclose(
                                    c,
                                    pct / 100 * d["periods"][j]["basis_mwh"],
                                    abs_tol=1e-8,
                                )
                                and math.isclose(net, g[j] - c, abs_tol=1e-8)
                                and math.isclose(imb, p[j] * net, abs_tol=1e-7)
                                and math.isclose(total, int(k) * c + imb, abs_tol=1e-7),
                                "Private scenario cashflow differs",
                            )
                        check(len(vol) == h, "Missing settlement slots")
            if example := scenarios["counterexample"]:
                traj = next(s for s in samples if s["id"] == example["scenario_id"])
                j = example["sp"] - 1
                check(
                    traj["price_gbp_mwh"][j] < 0
                    and d["periods"][j]["utc"] == example["utc"],
                    "Invalid negative-price witness",
                )
            paths += len(samples)
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    check(files == visited, "Unreferenced files in data release")
    return dict(
        access=access,
        resources=len(files),
        eligible_dates=len(eligible),
        exported_dates=dates,
        periods=slot_count,
        grid_rows=grids,
        individual_paths=paths,
        catalog_sha256=release["sha256"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--access", choices=("public", "local"), required=True)
    args = p.parse_args()
    print(json.dumps(verify_bundle(args.data, args.access), sort_keys=True))
