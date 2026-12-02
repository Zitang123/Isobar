"""Pre-join independent computational review, isolated one-open join, and private ledger replay."""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
from contextlib import ExitStack
from datetime import UTC, date, datetime
from pathlib import Path

from audit import (ANCHOR, FIT_PERMIT, JAN, NAMESPACE, PHASE, PHASE3, PHASE3_COMMIT,
                   REVIEWER, ROOT, RUN, Custody, digest, read, require, test_outcomes,
                   verified_json, write)
from isobar.calendar import instant
from isobar.freeze import canonical_bytes

MODELS = ("windfor_residual", "neural")
STRIKES = ("50", "70", "90")
WEIGHTS = ("0.00", "0.10", "0.25", "0.50", "1.00")
FILES = ("decisions.jsonl", "scenarios.jsonl", "frontiers.jsonl")


def is_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def code_map():
    includes = [*sorted((ROOT / "src/isobar").glob("*.py")), *sorted(PHASE.glob("*.py")),
                ROOT / "pyproject.toml", PHASE / "allowed-signers", PHASE / "protocol.json",
                ROOT / "docs/phase-2s/protocol.json", ROOT / "docs/blueprint/protocol-template.json",
                PHASE3 / "prefit.json", PHASE3 / "protocol.json"]
    return {str(p.relative_to(ROOT)): digest(p) for p in includes}


def check_prior():
    require(digest(PHASE / "allowed-signers") == ANCHOR, "Phase 4 trust anchor differs")
    subprocess.run(["python3", str(PHASE3 / "verify.py")], check=True, capture_output=True)


def json_lines(path):
    with path.open("rb") as f:
        for line in f:
            yield json.loads(line)


def check_grid(row, front, basis):
    expected_weights = set(WEIGHTS)
    require(set(row) == expected_weights, "Incomplete policy weights")
    means, losses = front["mean_revenue"], front["es_loss"]
    require(len(means) == len(losses) == 101 and all(map(math.isfinite, means + losses)),
            "Incomplete or nonfinite frontier")
    # Ascending loss groups; retain tied choices if no higher-mean point dominates.
    frontier = []
    groups = {}
    for index, loss in enumerate(losses):
        groups.setdefault(loss, []).append(index)
    higher = -math.inf
    for loss, indices in sorted(groups.items()):
        top = max(means[i] for i in indices)
        if top > higher:
            frontier.extend(i for i in indices if means[i] == top)
        higher = max(top, higher)
    require(sorted(frontier) == front["nondominated_hedge_pct"], "Pareto frontier differs")
    for text in WEIGHTS:
        w = float(text)
        utility = [m - w*e for m, e in zip(means, losses)]
        best = max(utility)
        chosen = next(i for i, v in enumerate(utility) if best-v <= .01 + 4*math.ulp(max(1., abs(best))))
        record = row[text]
        require(type(record["hedge_pct"]) is int and record["hedge_pct"] == chosen, "Hedge/tie mismatch")
        require(record["contract"] == [b*(chosen/100) for b in basis], "Contract vector differs")
        require(record["utility"] == utility[chosen] and record["mean_revenue"] == means[chosen]
                and record["es_loss"] == losses[chosen] and math.isfinite(record["var_loss"]),
                "Selected objective differs")


def check_decisions(folder, predictor_rows, models, split, inputs_hash):
    m = read(folder / "manifest.json")
    require(m["split"] == split and m["parent_permit_sha256"] == FIT_PERMIT and
            m["inputs_sha256"] == inputs_hash and m["fit_calls"] == m["test_target_reads"] == 0,
            "Unrecognised decision input or fit")
    require(m["frozen_artifact_maps"] == {name: models[name]["map_sha256"] for name in MODELS},
            "Fitted artifact map changed")
    require(set(m["files_sha256"]) == set(FILES), "Missing frozen output")
    for filename in FILES:
        require(digest(folder / filename) == m["files_sha256"][filename], "Decision file integrity failure")
    dates = []
    periods = 0
    with ExitStack() as stack:
        lines = [stack.enter_context((folder / name).open("rb")) for name in FILES]
        for predictor, day, scenarios, front in zip(predictor_rows, *(map(json.loads, f) for f in lines), strict=True):
            require(day["date"] == predictor["date"] == scenarios["date"] == front["date"], "Calendar mismatch")
            dates.append(day["date"])
            t = [int(instant(k).timestamp()) for k in predictor["delivery_utc"]]
            basis = [min(50., max(0., x/400)) for x in predictor["signal_mw"]]
            n = len(t)
            periods += n
            require(day["keys"] == t and day["basis"] == basis and
                    day["fixed"] == {"none":[0.]*n, "constant":[25.]*n, "full":basis},
                    "Frozen UTC, common basis, or fixed policy differs")
            require(set(day["models"]) == set(scenarios["models"]) == set(front["models"]) == set(MODELS),
                    "Missing model comparison")
            for name in MODELS:
                sc = scenarios["models"][name]
                require(all(is_sha(sc[k]) for k in ["paths_sha256", "keys_sha256", "weights_sha256",
                            "donor_indices_sha256", "eligible_donor_dates_sha256"]),
                        "Malformed scenario commitments")
                require(sc["shape"] == [1000,n,2] and sc["eligible_donors"] >= 100, "Insufficient path capacity")
                require(set(day["models"][name]) == set(front["models"][name]) == set(STRIKES), "Strike mismatch")
                for k in STRIKES:
                    check_grid(day["models"][name][k], front["models"][name][k], basis)
                    vs = day["fixed_var_loss"][name][k]
                    require(set(vs) == set(day["fixed"]) and all(map(math.isfinite, vs.values())),
                            "Missing comparator VaR")
            s0, s1 = [scenarios["models"][name] for name in MODELS]
            require(all(s0[k] == s1[k] for k in ["keys_sha256", "weights_sha256", "donor_indices_sha256",
                        "eligible_donor_dates_sha256"]), "Paired scenario support differs")
    require(dates == read(JAN/"fit-permit.json")["eligible_days"][split] and len(dates) == m["eligible_days"]
            and periods == m["eligible_slots"] and
            hashlib.sha256(canonical_bytes(dates)).hexdigest() == m["ordered_dates_sha256"],
            "Decision population differs")
    if split == "validation":
        require(all(m["verification"][name]["validation_path_replays"] == len(dates) for name in MODELS),
                "Incomplete equality check on original validation paths")
    return {"manifest_sha256": digest(folder / "manifest.json"), "files_sha256": m["files_sha256"],
            "days": len(dates), "slots": periods, "scenario_arrays": len(dates)*2,
            "grid_rows": len(dates)*6*101, "optimised_contract_vectors": len(dates)*30,
            "fixed_contract_vectors": len(dates)*3, "thresholds": m["fit_thresholds"]}


def verify_signature(path):
    require(digest(PHASE/"allowed-signers") == ANCHOR, "Unknown Phase 4 trust anchor")
    subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(PHASE/"allowed-signers"), "-I", REVIEWER,
                    "-n", NAMESPACE, "-s", str(path)+".sig"], input=path.read_bytes(), check=True,
                   capture_output=True)
    permit = read(path)
    require(permit["run"] == RUN and permit["namespace"] == NAMESPACE and permit["reviewer"] == REVIEWER
            and permit["decision"] == "ALLOW_ONE_ISOLATED_TEST_JOIN" and permit["phase3_commit"] == PHASE3_COMMIT,
            "Wrong permit, signer, run, base or decision")
    return permit


def independent_cashflows(frozen, ledger):
    """Read immutable ledger, independently reprice all five primary decisions and compute ES."""
    samples = {k: [] for k in (*MODELS, "none", "constant", "full")}
    slots = 0
    days = []
    largest_error = 0.0
    for day, actual in zip(json_lines(frozen/"decisions.jsonl"), json_lines(ledger), strict=True):
        require(day["date"] == actual["date"] and day["keys"] == actual["keys"], "Ledger coordinates differ")
        days.append(day["date"])
        generation, prices = actual["G_mwh"], actual["P_gbp_mwh"]
        require(len(generation) == len(prices) == len(day["keys"]), "Missing realised quantities")
        slots += len(prices)
        for name in samples:
            contract = (day["models"][name]["70"]["0.25"]["contract"]
                        if name in MODELS else day["fixed"][name])
            revenue = math.fsum(70*c + p*(g-c) for c,g,p in zip(contract, generation, prices, strict=True))
            original = actual["policies"]["70/0.25"][name]["revenue"]
            error = abs(revenue-original)
            largest_error = max(largest_error, error)
            require(error < 1e-6, "Realised cashflow independently failed")
            samples[name].append(revenue)
    n = len(days)
    require(n == len(set(days)) and n > 0, "Nonunique or empty ledger")
    stats = {}
    for name, flows in samples.items():
        mean = math.fsum(flows)/n
        losses = sorted((-x for x in flows), reverse=True)
        integral, remainder = divmod(n, 20)
        es = (20*math.fsum(losses[:integral]) + (remainder*losses[integral] if remainder else 0.))/n
        # Independently check the expected-shortfall convex threshold identity.
        threshold = losses[integral]
        dual = threshold + 20 * math.fsum(max(x-threshold, 0.) for x in losses)/n
        require(abs(es-dual) < 1e-6, "Independent tail formulations disagree")
        stats[name] = {"mean_revenue": mean, "es_loss": es, "utility": mean - .25*es}
    return {"status": "PASS", "days": n, "slots": slots, "primary_cashflows_recomputed": 5*n,
            "max_absolute_cashflow_difference_gbp": largest_error, "tail_mass_in_days": n/20,
            "aggregate": stats, "neural_minus_windfor_utility": stats["neural"]["utility"]-stats["windfor_residual"]["utility"],
            "ledger_sha256": digest(ledger), "decisions_sha256": digest(frozen/"decisions.jsonl")}


def compare_report(replay, result):
    """Parent scorer's public schema is checked here before releasing any headline."""
    primary = result["conditions"]["70/0.25"]
    for name, s in replay["aggregate"].items():
        for key in s:
            require(abs(s[key]-primary["policies"][name][key]) < 1e-6, "Published policy aggregate differs")
    return replay


def reserve(path, permit_sha):
    """Atomic consumption of the phase-scoped single event on its reserved custody worker."""
    reservation = read(path)
    require(reservation["run"] == RUN and reservation["permit_sha256"] == permit_sha and
            reservation["status"] == "RESERVED_CREATE_ONLY" and reservation["allow_overwrite"] is False
            and reservation["custody_worker"] and reservation["object_path"] and reservation["etag"],
            "Missing durable create-only event witness")
    return reservation


def event_marker(fixed_path, record):
    fixed_path.parent.mkdir(parents=True, exist_ok=True)
    with fixed_path.open("xb") as f:
        f.write(canonical_bytes(record))
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(fixed_path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def inspect_decisions(args):
    evidence = verified_json(args.model_check, "f78fc414dad0937091d4e4d73a3dbfd1f8b0a4b45482e9e1fff0e60cc97d54a7")
    permit = verified_json(JAN/"fit-permit.json", FIT_PERMIT)
    raw_hash = (verified_json(PHASE/"predictor-evidence.json", "9cd6bea4117111d94b9cc6d947779b98e3e574a39a58203d51b7faa2a3381342")["predictors_sha256"]
                if args.split == "test" else permit["projection_sha256"]["validation"])
    projected = verified_json(args.predictors, raw_hash)
    result = check_decisions(args.decisions, projected, evidence["models"], args.split, raw_hash)
    out = {"status": "PASS", "split": args.split, "inputs_sha256": raw_hash, **result}
    write(args.out, out)
    return out


def external_bootstrap(split, frozen, ledger=None, scored=None):
    """Re-derive PCG64 block draws independently, and optionally reprice paired intervals."""
    import numpy as np
    from datetime import timedelta

    windows = read(JAN/"windows.json")
    dt0, dt1 = [date.fromisoformat(k) for k in windows["boundaries"][split]]
    labels = [str(dt0 + timedelta(days=i)) for i in range(1 + (dt1-dt0).days)]
    n = len(labels)
    keep = np.array([k in set(windows["eligible_days"][split]) for k in labels])
    encoded = canonical_bytes([1733, split, "common", "common", "common"])
    seed = int.from_bytes(hashlib.sha256(encoded).digest()[:8],"big")
    require(frozen["replicates"] == 2000 and frozen["calendar_sha256"] ==
            hashlib.sha256(canonical_bytes(labels)).hexdigest() and frozen["common_mask_sha256"] ==
            hashlib.sha256(keep.astype("u1").tobytes()).hexdigest(), "Bootstrap calendar disagrees")
    if ledger:
        day_map = {r["date"]: [r["policies"]["70/0.25"][name]["revenue"] for name in MODELS]
                   for r in json_lines(ledger)}
        v = np.array([day_map.get(k,[float("nan")]*2) for k in labels])
    replay = {}
    for length in (7,3,14):
        rng = np.random.Generator(np.random.PCG64(seed))
        indices = np.empty((2000,n),dtype="<i4")
        diff = []
        for index in indices:
            starts = rng.integers(0, n-length+1, size=math.ceil(n/length))
            index[:] = np.concatenate([np.arange(s,s+length) for s in starts])[:n]
            if ledger:
                paths = v[index[keep[index]]]
                losses = np.sort(-paths,axis=0)[::-1]
                count = len(paths)
                threshold = losses[count//20]
                risk = threshold + np.maximum(losses-threshold, 0).sum(axis=0)*20/count
                means = paths.mean(axis=0)
                utility = means - .25*risk
                diff.append(float(utility[1]-utility[0]))
        sha = hashlib.sha256(indices.tobytes()).hexdigest()
        require(sha == frozen["index_sha256"][str(length)], "Bootstrap index re-derivation differs")
        if ledger:
            interval = np.quantile(diff,[.025,.975]).tolist()
            official = scored["bootstrap"][str(length)]["paired_95"]["neural minus windfor_residual"]["utility"]
            require(max(abs(x-y) for x,y in zip(interval,official))<1e-6,
                    "Independent paired interval differs")
            replay[str(length)] = interval
    return replay


def validated_ledger(folder, frozen, split):
    score = read(folder/"aggregate.json")
    ledger = folder/"cashflows.jsonl"
    require(score["split"] == split and score["ledger_sha256"] == digest(ledger), "Wrong scoring record")
    replay = compare_report(independent_cashflows(frozen, ledger),score)
    replay["bootstrap_primary_95"] = external_bootstrap(split,score["bootstrap_freeze"],ledger,score)
    replay["aggregate_sha256"] = digest(folder/"aggregate.json")
    return replay


def candidate(a):
    check_prior()
    from score import bootstrap_freeze
    require(re.fullmatch(r"[0-9a-f]{40}", a.checkpoint), "A verified public prejoin checkpoint is required")
    custody = Custody(a.raw, a.bundle)
    evidence = read(PHASE/"predictor-evidence.json")
    require(digest(a.predictors)==evidence["predictors_sha256"], "Predictor artifact differs")
    model = read(PHASE/"model-check.json")["models"]
    checks = {}
    for split, folder, proj, key in (
        ("test",a.test,a.predictors,evidence["predictors_sha256"]),
        ("validation",a.validation,a.bundle/"projections/validation.json",
         verified_json(JAN/"fit-permit.json",FIT_PERMIT)["projection_sha256"]["validation"])
    ):
        data = verified_json(proj,key)
        out = check_decisions(folder,data,model,split,key)
        observed = {k:v for k,v in read(PHASE/(split+"-audit.json")).items()
                    if k not in ("status","split","inputs_sha256")}
        require(out == observed, "Reopened decision freeze differs from independent worker check")
        checks[split] = out
    second = read(a.replay)
    require(second["verified"] is True and second["all_match"] is True and second["eligible_days"]==365 and
            second["inputs_sha256"]==evidence["predictors_sha256"] and
            second["primary_files_sha256"] == second["replay_files_sha256"] == checks["test"]["files_sha256"],
            "Second predictor inference did not reproduce decisions and scenario commitments")
    boot = bootstrap_freeze("test")
    require(read(a.bootstrap) == boot,"Independent regenerated bootstrap freeze differs")
    external_bootstrap("test", boot)
    validation = validated_ledger(a.validation_score, a.validation, "validation")
    validations = read(PHASE/"validation-audit.json")
    require(validation["days"]==validations["days"]==90 and validation["slots"]==validations["slots"]==4320,
            "Validation settlement reproduction incomplete")
    files = {k:digest(PHASE/k) for k in ("model-check.json","predictor-evidence.json","validation-audit.json","test-audit.json")}
    require(files["model-check.json"]=="f78fc414dad0937091d4e4d73a3dbfd1f8b0a4b45482e9e1fff0e60cc97d54a7"
            and files["predictor-evidence.json"]=="9cd6bea4117111d94b9cc6d947779b98e3e574a39a58203d51b7faa2a3381342",
            "Independent evidence commitment differs")
    import sys
    fixture = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_decision.py"],
                             check=True, capture_output=True, cwd=ROOT)
    require(b"OK" in fixture.stderr and b"Ran 0 tests" not in fixture.stderr, "Fixture gate incomplete")
    return dict(run=RUN,reviewer=REVIEWER,reviewer_class="independent computational reviewer",
                prejoin_git_checkpoint=a.checkpoint,
                namespace=NAMESPACE,phase3_commit=PHASE3_COMMIT,decision="ALLOW_ONE_ISOLATED_TEST_JOIN",
                source_code_sha256=code_map(), fixture_sha256=digest(ROOT/"tests/test_decision.py"),
                original_fit_permit_sha256=FIT_PERMIT,
                private_parents=read(JAN/"fit-permit.json")["parent_sha256"],
                prejoin_reports_sha256=files, reopened_decisions=checks,
                protocol_sha256=digest(PHASE/"protocol.json"), bootstrap=boot, bootstrap_file_sha256=digest(a.bootstrap),
                independent_inference_replay_sha256=digest(a.replay), model_artifacts=model,
                validation_ledger_replay=validation, prior_test_scoring_events=0,
                common_mask_sha256=boot["common_mask_sha256"], eligible_ordered_utc_sha256=evidence["ordered_utc_key_sha256"],
                target_sources=["FUELHH","DISEBSP"], allowed_events=1, sealed_until_reservation=True)


def joined(a):
    # Refuse before constructing a target-reading iterator.
    check_prior()
    permit = verify_signature(a.permit)
    require(permit["source_code_sha256"] == code_map() and digest(PHASE/"protocol.json") == permit["protocol_sha256"]
            and all(digest(PHASE/name) == sha for name, sha in permit["prejoin_reports_sha256"].items()),
            "Approved protocol, code or prejoin reports changed")
    require(digest(a.test/"manifest.json")==permit["reopened_decisions"]["test"]["manifest_sha256"] and
            all(digest(a.test/name)==sha for name,sha in permit["reopened_decisions"]["test"]["files_sha256"].items()),
            "Approved test decisions changed")
    require(digest(a.predictors)==read(PHASE/"predictor-evidence.json")["predictors_sha256"] and
            digest(PHASE/"predictor-evidence.json")==permit["prejoin_reports_sha256"]["predictor-evidence.json"],
            "Predictor source changed")
    witness = reserve(a.reservation, digest(a.permit))
    custody = Custody(a.raw, a.bundle)
    require(witness["custody_worker"] == "sbx_1GljWBYf0wrQVRSzqcETEQl6Uq4Q", "Wrong worker")
    from score import bootstrap_freeze, score_once
    require(bootstrap_freeze("test") == permit["bootstrap"], "Bootstrap differs")
    a.out.mkdir(parents=True,exist_ok=False)
    marker = ROOT/"var/private-runs/phase4/audit-events"/(RUN+".json")
    event_marker(marker, dict(run=RUN, permit_sha256=digest(a.permit), reservation_sha256=digest(a.reservation),
                              scoring_worker=witness["custody_worker"], opened_utc=datetime.now(UTC).isoformat()))
    score_once(a.test, test_outcomes(custody, custody.dates), a.out, permit["reopened_decisions"]["test"]["thresholds"])
    result = validated_ledger(a.out, a.test, "test")
    require(result["days"]==custody.target_source_days==365 and result["slots"]==17520,"Target join incomplete")
    result.update(scoring_events=1, independent_replay_from_ledger=True,
                  unique_source_receipts=dict((s,sum(x==s for x,_ in custody.opened)) for s in ("FUELHH","DISEBSP")),
                  event_marker_sha256=digest(marker), permit_sha256=digest(a.permit),
                  reservation_sha256=digest(a.reservation), scored_at_utc=datetime.now(UTC).isoformat())
    write(a.out/"independent-score.json",result)
    return result


def main():
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="action",required=True)
    groups={"inspect":("decisions","predictors","model_check","out"),
            "candidate":("raw","bundle","predictors","test","validation","validation_score","replay","bootstrap","out"),
            "join":("raw","bundle","predictors","test","permit","reservation","out"),
            "verify":("permit",),
            "replay":("scoring","decisions","out")}
    for name,options in groups.items():
        cmd=sub.add_parser(name)
        for opt in options:
            cmd.add_argument("--"+opt.replace("_","-"),required=True,type=Path)
        if name=="candidate":
            cmd.add_argument("--checkpoint",required=True)
        if name in ("inspect","replay"):
            cmd.add_argument("--split",choices=("validation","test"),required=True)
    a=cli.parse_args()
    if a.action=="inspect":
        print(json.dumps(inspect_decisions(a),sort_keys=True))
    elif a.action=="candidate":
        value=candidate(a)
        write(a.out,value)
        print("Unsigned candidate verified",digest(a.out))
    elif a.action=="verify":
        verify_signature(a.permit)
        print("Phase 4 signature verified",digest(a.permit))
    elif a.action=="replay":
        write(a.out,validated_ledger(a.scoring,a.decisions,a.split))
        print("Independent ledger replay verified",digest(a.out))
    elif a.action=="join":
        print(json.dumps(joined(a),sort_keys=True))


if __name__=="__main__":
    main()
