"""Export the frozen WINDFOR reference as a static replay, without any target reader."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import TypedDict

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "docs/phase-4"))
from isobar.calendar import LONDON, cutoff, slots
from isobar.freeze import canonical_bytes
from isobar.recovery_models import _couple
from predict import PARENT_PERMIT, array_sha, features, file_sha, restore, verify

P4 = ROOT / "docs/phase-4"
QUALIFICATION = ROOT / "docs/january-qualification/2026-12-02"
REV = "dadd0331f70d89ddde1cb6325a77ec411e24d975"
MODEL = "windfor_residual"
BASE_URL = f"https://github.com/Zitang123/Isobar/blob/{REV}/"
ATTRIBUTION = "Contains BMRS data © Elexon Limited copyright and database right 2026."
RIGHTS = ROOT / "docs/phase-2r/source-policy.json"
CASE_ROLES = {
    "2025-11-01": "Opening delivery day",
    "2026-01-19": "Independent review date",
    "2026-03-29": "Spring clock change",
    "2026-10-25": "Autumn clock change",
}
WEIGHTS = ("0.00", "0.10", "0.25", "0.50", "1.00")
STRIKES = ("50", "70", "90")
# Empirical inverse CDF at these exact integer per-mille probabilities.
PERMILLE = [10, *range(50, 1000, 50), 990]
POINTERS = {
    "permit.json": "8bc7f00a82725168b4516c8464c89e63694732d1d1df7ce907e1ee3fca4d45df",
    "test.json": "f30b6a322cdee1bd1a77234a59390044d48e29b334862a5fbcdebd6009381a9f",
    "independent-score.json": "c0df4f1f372996ec8aacb6e09fee3a0ec13411e2e5e1c5b7c6c3b09f5336f442",
}


class Descriptor(TypedDict):
    path: str
    sha256: str
    bytes: int


class GridPoint(TypedDict):
    hedge_pct: int
    mean_revenue: float
    es_loss: float
    efficient: bool


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, expected=None):
    return json.loads((verify(path, expected) if expected else path).read_bytes())


def emit(root, rel, record) -> Descriptor:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical_bytes(record) + b"\n"
    with path.open("xb") as f:
        f.write(data)
    return {
        "path": str(rel),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }


def iso(value):
    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def committed_rows(directory, name, expected, eligible, selected):
    """Reject partial, reordered, repeated or superseded decision archives."""
    path = verify(directory / name, expected)
    result = {}
    labels = []
    with path.open("rb") as f:
        for line in f:
            row = json.loads(line)
            label = row["date"]
            labels.append(label)
            if label in selected:
                result[label] = row
    check(labels == eligible and set(result) == selected, f"Incorrect {name} dates")
    return result


def grid_and_choices(decisions, frontiers):
    result = {}
    for k in STRIKES:
        frozen = frontiers["models"][MODEL][k]
        policy = decisions["models"][MODEL][k]
        indices = set(frozen["nondominated_hedge_pct"])
        grid: list[GridPoint] = [
            {
                "hedge_pct": h,
                "mean_revenue": mean,
                "es_loss": es,
                "efficient": h in indices,
            }
            for h, (mean, es) in enumerate(
                zip(frozen["mean_revenue"], frozen["es_loss"], strict=True)
            )
        ]
        check(
            len(grid) == 101 and set(policy) == set(WEIGHTS),
            "Incomplete frozen grid or choices",
        )
        choices = {
            w: {
                key: item[key]
                for key in (
                    "hedge_pct",
                    "mean_revenue",
                    "es_loss",
                    "var_loss",
                    "utility",
                )
            }
            for w, item in policy.items()
        }
        result[k] = {"grid": grid, "choice": choices}
    return result


def sampled_paths(values, decisions, times):
    """Small deterministic path selection with one signed-price counterexample, when present."""
    negative = np.argwhere(values[:, :, 1] < 0)
    selected = [0, 1]
    witness = None
    if len(negative):
        seq, period = map(int, negative[0])
        if seq not in selected:
            selected.append(seq)
        witness = {
            "scenario_id": f"S{seq + 1:04d}",
            "utc": iso(times[period]),
            "sp": period + 1,
        }
    result = []
    for s in selected:
        g, p = values[s].T
        settlement = {}
        for k in STRIKES:
            settlement[k] = {}
            for w in WEIGHTS:
                c = np.asarray(decisions["models"][MODEL][k][w]["contract"])
                imbalance = g - c
                cashout = p * imbalance
                settlement[k][w] = {
                    "contract_mwh": c.tolist(),
                    "imbalance_mwh": imbalance.tolist(),
                    "cashout_gbp": cashout.tolist(),
                    "revenue_gbp": (int(k) * c + cashout).tolist(),
                }
        result.append(
            {
                "id": f"S{s + 1:04d}",
                "generation_mwh": g.tolist(),
                "price_gbp_mwh": p.tolist(),
                "settlements": settlement,
            }
        )
    return result, witness


def day_pair(context, row, decisions, frontiers, scenarios, model, cal, commitment):
    label = row["date"]
    day = date.fromisoformat(label)
    times = slots(day)
    f = features(row)
    bank = cal.windows(len(times))
    sc = _couple(model.predict(f), cal, bank, f.origin)
    reference = scenarios["models"][MODEL]
    check(sc.values.shape == (1000, len(times), 2), "Scenario shape changed")
    for a, dtype, key in (
        (sc.values, "<f8", "paths_sha256"),
        (sc.weights, "<f8", "weights_sha256"),
        (sc.keys, "<i8", "keys_sha256"),
        (sc.donor_indices, "<i8", "donor_indices_sha256"),
    ):
        check(array_sha(a, dtype) == reference[key], f"Frozen {key} differs on {label}")
    check(
        np.array_equal(sc.weights, np.full(1000, 0.001)),
        "Equal-mass quantiles require equal scenario weights",
    )
    check(
        sc.keys.tolist() == decisions["keys"]
        and np.array_equal(decisions["basis"], f.contract_basis_mwh),
        "Decision coordinate or basis mismatch",
    )
    ranked = np.sort(sc.values, axis=0)
    ranks = np.array(PERMILLE) - 1
    periods = []
    for i, utc in enumerate(times):
        g, p = ranked[:, i, :].T
        periods.append(
            {
                "utc": iso(utc),
                "local": utc.astimezone(LONDON).strftime("%H:%M %Z"),
                "sp": i + 1,
                "basis_mwh": None,
                "generation": {
                    "p10": float(g[99]),
                    "p50": float(g[499]),
                    "p90": float(g[899]),
                    "cdf": [
                        {"q": k / 1000, "value": float(v)}
                        for k, v in zip(PERMILLE, g[ranks], strict=True)
                    ],
                },
                "price": {
                    "p10": float(p[99]),
                    "p50": float(p[499]),
                    "p90": float(p[899]),
                    "negative_paths": int(np.count_nonzero(p < 0)),
                },
            }
        )
    shared = {
        **context,
        "schema": "isobar.day/1",
        "date": label,
        "cutoff_utc": iso(cutoff(day)),
        "model": MODEL,
        "scope": "qualified historical origin",
        "evidence_class": "simulated_forecast",
        "decision": grid_and_choices(decisions, frontiers),
        "scenario_summary": {
            key: reference[key]
            for key in ("eligible_donors", "drawn_donors", "dst_fallback")
        },
        "asof_proof": {
            "source": "WINDFOR",
            "published_no_later_than_cutoff": True,
            "earliest_publish_utc": min(row["publish_utc"]),
            "latest_publish_utc": max(row["publish_utc"]),
            "native_to_delivery_offset_minutes": [0, 30],
            "asof_snapshot_utc": context["snapshot_utc"],
        },
        "sources": {
            "scenario_sha256": reference["paths_sha256"],
            "decisions_sha256": commitment["decisions.jsonl"],
            "frontiers_sha256": commitment["frontiers.jsonl"],
            "scenarios_file_sha256": commitment["scenarios.jsonl"],
            "predictors_sha256": context["predictors_sha256"],
        },
        "assumptions": {
            "national_share": "1/200",
            "generation": "uncapped MWh",
            "basis": "clip(WINDFOR MW / 400, 0, 50) MWh",
            "strikes_gbp_mwh": [50, 70, 90],
            "risk_weights": [0, 0.1, 0.25, 0.5, 1],
            "tail_mass": 0.05,
        },
        "quantile_method": "Inverse empirical CDF on 1,000 equiprobable calibrated joint draws",
    }
    public = {
        **shared,
        "periods": periods,
        "basis_access": "restricted",
        "scenarios": {
            "count": 1000,
            "access": "restricted",
            "paths": [],
            "counterexample": None,
        },
    }
    local_periods = [
        {**period, "basis_mwh": float(b)}
        for period, b in zip(periods, decisions["basis"], strict=True)
    ]
    paths, witness = sampled_paths(sc.values, decisions, times)
    local = {
        **shared,
        "periods": local_periods,
        "basis_access": "local",
        "scenarios": {
            "count": 1000,
            "access": "local",
            "paths": paths,
            "counterexample": witness,
        },
    }
    return public, local


def metrics(context):
    source = read(P4 / "test.json", POINTERS["test.json"])
    oracle = read(P4 / "independent-score.json", POINTERS["independent-score.json"])
    check(
        oracle["aggregate_sha256"] == POINTERS["test.json"]
        and oracle["scoring_events"] == 1,
        "Benchmark detached from verified scoring event",
    )
    condition = source["conditions"]["70/0.25"]
    bounds = source["bootstrap"]["7"]["paired_95"]
    by = condition["policies"]
    labels = {
        "none": "No advance contract",
        "windfor_residual": "WINDFOR residual",
        "neural": "Neural",
        "constant": "Constant 50 MW",
        "full": "Full forecast basis",
    }
    singles = [
        {
            "id": key,
            "label": label,
            **{
                m: by[key][m]
                for m in ("mean_revenue", "var_loss", "es_loss", "utility")
            },
        }
        for key, label in labels.items()
    ]
    comparisons = []
    for a, b in (
        ("neural", "windfor_residual"),
        ("neural", "none"),
        ("windfor_residual", "none"),
        ("neural", "constant"),
        ("windfor_residual", "constant"),
        ("neural", "full"),
        ("windfor_residual", "full"),
    ):
        key = a + " minus " + b
        lo, hi = bounds[key]["utility"]
        comparisons.append(
            {
                "policy": a,
                "reference": b,
                "difference": condition["paired"][key]["utility"],
                "low": lo,
                "high": hi,
            }
        )
    neural = read(
        ROOT / "docs/phase-3/validation.json",
        "67c7976ed7f408b32bb6137a80513fa63d4cb52f7ed4e19311c55ac66d3fde34",
    )
    conventional = read(
        QUALIFICATION / "baseline-validation.json",
        read(ROOT / "docs/phase-3/entry.json")["baseline_summary_sha256"],
    )
    sources = {
        "neural": neural["offsets_equal_day"],
        **conventional["validation_metrics_equal_day"],
    }
    validation = [
        {
            "model": model,
            "target": target,
            "offset": offset,
            "pinball": table[offset][target]["pinball"]["estimate"],
            "crps": table[offset][target]["crps"]["estimate"],
            "coverage90": table[offset][target]["coverage_0.90"]["estimate"],
        }
        for model, table in sources.items()
        for offset in ("combined", "offset_0", "offset_30")
        for target in ("G", "P")
    ]
    return {
        **context,
        "schema": "isobar.metrics/1",
        "validation": {"days": 90, "periods": 4320, "scores": validation},
        "evidence_class": "realised_historical_aggregate",
        "days": condition["days"],
        "slots": condition["half_hours"],
        "tail_days": condition["tail_day_equivalents"],
        "first": "2025-11-01",
        "last": "2026-10-31",
        "excluded_days": source["exclusions"],
        "confidence": 0.95,
        "block_days": 7,
        "replicates": 2000,
        "status": "inconclusive",
        "terms": {"strike": 70, "risk_weight": 0.25},
        "unit": "GBP per delivery day",
        "policies": singles,
        "primary": comparisons[0],
        "comparisons": comparisons,
        "stress": {
            "negative_price_days": source["stress"]["negative_price"]["days"],
            "negative_price_slots": source["slot_counts"]["negative_slots"],
        },
        "source_sha256": POINTERS["test.json"],
        "ledger_sha256": source["ledger_sha256"],
    }


def provenance(context, decision_hashes, permit):
    parents = permit["private_parents"]
    review = read(RIGHTS)
    rights = review["rights"]
    check(
        rights["status"] == "PASS_PRIVATE_RESEARCH_AND_ATTRIBUTED_AGGREGATES"
        and rights["attribution"] == ATTRIBUTION
        and rights["private_research_allowed"],
        "Source rights not qualified",
    )
    transport = read(QUALIFICATION / "london-transport.json")["bulk_job"]
    sources = []
    for identifier, title, link in (
        (
            "WINDFOR",
            "Official hour-start generation forecast",
            "https://bmrs.elexon.co.uk/wind-generation",
        ),
        (
            "FUELHH",
            "National wind generation outturn",
            "https://bmrs.elexon.co.uk/api-documentation/endpoint/datasets/FUELHH",
        ),
        (
            "DISEBSP",
            "Indicative single imbalance price",
            "https://bmrs.elexon.co.uk/system-prices",
        ),
    ):
        sources.append(
            {
                "id": identifier,
                "title": title,
                "url": link,
                "attribution": ATTRIBUTION,
                "licence": rights["url"],
                "revision": "v1.2 pinned source receipt collection",
                "sha256": parents["raw_manifest"],
                "hash_scope": "complete registered raw receipt manifest",
                "snapshot_utc": context["snapshot_utc"],
                "archive_bulk_acquisition_utc": [
                    transport["start_utc"],
                    transport["end_utc"],
                ],
                "availability": (
                    "WINDFOR release time verified before origin; see selected day."
                    if identifier == "WINDFOR"
                    else "Frozen target versions used only in earlier research. "
                    "Historical availability of the final price revision at training time is unproved."
                ),
            }
        )
    public_files = (
        ("model", "WINDFOR residual fit and calibration", "docs/phase-3/entry.json"),
        (
            "decision",
            "All 101 choices and the committed policy",
            "docs/phase-4/test-audit.json",
        ),
        (
            "forecast",
            "Predictor-only UTC and publication audit",
            "docs/phase-4/predictor-evidence.json",
        ),
        (
            "benchmark",
            "Five-policy common-day ledger aggregate",
            "docs/phase-4/test.json",
        ),
        (
            "review",
            "Independent reproduction of realised cashflows",
            "docs/phase-4/independent-score.json",
        ),
        (
            "validation",
            "Frozen Phase 3 model validation results",
            "docs/phase-3/validation.json",
        ),
        (
            "rights",
            "Private-research and aggregate rights register",
            "docs/phase-2r/source-policy.json",
        ),
        ("protocol", "Qualified hour-start protocol", "docs/phase-2s/protocol.json"),
    )
    for identifier, title, rel in public_files:
        sources.append(
            {
                "id": identifier,
                "title": title,
                "url": BASE_URL + rel,
                "revision": REV,
                "sha256": file_sha(ROOT / rel),
                "attribution": "ISOBAR research, derived from Elexon BMRS.",
            }
        )
    return {
        **context,
        "schema": "isobar.evidence/1",
        "units": {
            "generation": "MWh per half-hour",
            "price": "GBP/MWh",
            "revenue": "GBP per delivery day",
        },
        "sources": sources,
        "frozen_file_sha256": decision_hashes,
        "notes": [
            "Every public quantile describes a simulated distribution conditioned on a qualified historical origin.",
            "The held-out benchmark is a previously scored historical aggregate, common to every displayed date.",
            "The footprint is a hypothetical national wind share. All contract prices are illustrative.",
            "Individual model inputs, official numeric basis vectors and path trajectories are restricted to local replay.",
            "The original receipt manifest identifies source versions. The snapshot timestamp is a freeze time, not the price publication time.",
        ],
    }


def write_catalog(staging, context, access, records, benchmark, evidence, eligible):
    run = context["run_id"]
    base = Path("v1/runs") / run
    key = hashlib.sha256(canonical_bytes(evidence) + b"\n").hexdigest()
    proof = emit(staging, base / "evidence" / (key + ".json"), evidence)
    table = emit(staging, base / "metrics.json", benchmark)
    days = []
    for case in records:
        label = case["date"]
        ref = emit(staging, base / "days" / (label + ".json"), case)
        days.append(
            {
                "date": label,
                "case_role": CASE_ROLES.get(label, "Additional eligible origin"),
                "periods": len(case["periods"]),
                "cutoff_utc": case["cutoff_utc"],
                "artifact": ref,
            }
        )
    index = {
        **context,
        "schema": "isobar.replay/1",
        "access": access,
        "status": "archived",
        "default_date": days[0]["date"],
        "dates": days,
        "eligible_dates": eligible,
        "benchmarks": table,
        "provenance": proof,
        "units": evidence["units"],
        "model": MODEL,
        "release_time_utc": "2026-12-02T11:13:25.666101Z",
        "release_time_scope": "upstream Phase 4 scored evidence freeze",
        "status_reason": "Immutable historical replay",
        "scope": f"{len(days)} exported research origins from {len(eligible)} eligible days",
    }
    desc = emit(staging, base / "index.json", index)
    cat = emit(
        staging,
        "v1/manifest.json",
        {
            "schema": "isobar.catalog/1",
            "modes": [access],
            "runs": [{"run_id": run, "index": desc}],
        },
    )
    emit(staging, "release.json", {"manifest": cat["path"], "sha256": cat["sha256"]})


def run(baseline, frozen, predictors, output, dates=None):
    if output.exists():
        raise FileExistsError(output)
    permit = read(P4 / "permit.json", POINTERS["permit.json"])
    prior = read(QUALIFICATION / "fit-permit.json", PARENT_PERMIT)
    eligible = prior["eligible_days"]["test"]
    desired = list(CASE_ROLES) if dates is None else dates
    selected = set(desired)
    check(
        len(selected) == len(desired)
        and bool(selected)
        and selected.issubset(eligible),
        "Requested dates must be distinct frozen eligible delivery dates",
    )
    split = permit["reopened_decisions"]["test"]
    manifest = read(frozen / "manifest.json", split["manifest_sha256"])
    commitment = split["files_sha256"]
    check(
        manifest["files_sha256"] == commitment and manifest["split"] == "test",
        "Wrong decision freeze",
    )
    rows = {
        name: committed_rows(frozen, name, sha, eligible, selected)
        for name, sha in commitment.items()
    }
    predict_hash = read(P4 / "predictor-evidence.json")["predictors_sha256"]
    check(
        predict_hash == manifest["inputs_sha256"],
        "Forecast input differs from frozen decision parents",
    )
    projection = read(predictors, predict_hash)
    check([r["date"] for r in projection] == eligible, "Forecast calendar differs")
    model, cal, _ = restore(
        MODEL,
        baseline,
        *(
            cutoff(date.fromisoformat(prior["boundaries"][r][0]))
            for r in ("calibration", "validation")
        ),
    )
    context = {
        "run_id": permit["run"],
        "study_revision": REV,
        "methodology": "v1.2",
        "snapshot_utc": prior["snapshot_utc"],
        "predictors_sha256": predict_hash,
    }
    records = {"public": [], "local": []}
    for row in projection:
        label = row["date"]
        if label in selected:
            for access, case in zip(
                ("public", "local"),
                day_pair(
                    context,
                    row,
                    rows["decisions.jsonl"][label],
                    rows["frontiers.jsonl"][label],
                    rows["scenarios.jsonl"][label],
                    model,
                    cal,
                    commitment,
                ),
                strict=True,
            ):
                records[access].append(case)
    if dates is None:
        check(
            any(c["scenarios"]["counterexample"] for c in records["local"]),
            "No verified negative-price counterexample",
        )
    bench = metrics(context)
    evidence = provenance(context, commitment, permit)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staging = Path(tmp) / "output"
        for access, days in records.items():
            write_catalog(
                staging / access, context, access, days, bench, evidence, eligible
            )
        os.rename(staging, output)
    for access in records:
        print(
            access,
            "catalog",
            file_sha(output / access / "v1/manifest.json"),
            len(records[access]),
            "historical origins",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "frozen", "predictors", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument(
        "--date",
        action="append",
        dest="dates",
        help="Repeat for specific eligible dates. Defaults to the four review origins.",
    )
    args = p.parse_args()
    os.umask(0o077)
    run(args.baseline, args.frozen, args.predictors, args.output, args.dates)
