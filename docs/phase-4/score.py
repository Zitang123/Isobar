"""Settle frozen portfolios and analyse a private immutable ledger. GBP per delivery day."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

import numpy as np

from isobar.calendar import instant
from isobar.decision import STRIKES, RISK_WEIGHTS, cashflows
from isobar.freeze import canonical_bytes
from isobar.scenarios import rng_for

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ROOT / "docs/january-qualification/2026-12-02/windows.json"
MODELS = ("windfor_residual", "neural")
POLICIES = ("neural", "windfor_residual", "none", "constant", "full")
PRIMARY = "70/0.25"
BLOCKS = (7, 3, 14)


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, data):
    with path.open("xb") as stream:
        stream.write(canonical_bytes(data) + b"\n")


def calendar(split):
    win = read(WINDOWS)
    first, last = map(date.fromisoformat, win["boundaries"][split])
    return [(first + timedelta(days=i)).isoformat() for i in range((last-first).days+1)]


def bootstrap_indices(n, block, split):
    if n < block:
        raise ValueError("Calendar shorter than bootstrap block")
    rng = rng_for(1733, split)
    starts = rng.integers(n-block+1, size=(2000, (n+block-1)//block))
    return np.ascontiguousarray((starts[:, :, None]+np.arange(block)).reshape(2000, -1)[:, :n], dtype="<i4")


def bootstrap_freeze(split):
    dates = calendar(split)
    eligible = read(WINDOWS)["eligible_days"][split]
    mask = np.isin(dates, eligible)
    return dict(split=split, dates=len(dates), eligible_days=int(mask.sum()), first=dates[0], last=dates[-1],
                calendar_sha256=hashlib.sha256(canonical_bytes(dates)).hexdigest(),
                common_mask_sha256=hashlib.sha256(mask.astype("u1").tobytes()).hexdigest(),
                index_sha256={str(b):hashlib.sha256(bootstrap_indices(len(dates), b, split).tobytes()).hexdigest()
                              for b in BLOCKS}, replicates=2000, dtype="<i4", numpy=np.__version__)


def settle(day, actual, thresholds):
    keys = [int(instant(x).timestamp()) for x in actual["delivery_utc"]]
    if day["date"] != actual["date"] or day["keys"] != keys:
        raise ValueError("Frozen decisions and source UTC do not align")
    g, p = (np.asarray(actual[k], dtype=float) for k in ("G_mwh", "P_gbp_mwh"))
    if g.shape != p.shape or g.shape != (len(keys),) or len(keys) not in (46, 48, 50):
        raise ValueError("Incompatible delivery-day shape")
    policies, quadrants = {}, {}
    for strike in STRIKES:
        k = str(strike)
        for weight in RISK_WEIGHTS:
            w = f"{weight:.2f}"
            records = {}
            for name in POLICIES:
                if name in MODELS:
                    selection = day["models"][name][k][w]
                    c, h = selection["contract"], selection["hedge_pct"]
                    var = {name:selection["var_loss"]}
                else:
                    c = day["fixed"][name]
                    h = {"none":0, "full":100, "constant":None}[name]
                    var = {model:day["fixed_var_loss"][model][k][name] for model in MODELS}
                revenue, cashout = cashflows(g, p, c, strike)
                records[name] = dict(revenue=float(revenue), cashout=float(cashout), hedge_pct=h,
                                     contract_mwh=float(np.sum(c)), var_loss=var)
                if strike == 70 and weight == .25:
                    vol = g-c
                    quadrants[name] = {}
                    for sign, pm in (("negative",p<0),("positive",p>0),("zero",p==0)):
                        for side, vm in (("shortfall",vol<0), ("surplus",vol>0),("balanced",vol==0)):
                            take = pm & vm
                            quadrants[name][sign+"_"+side] = [int(take.sum()),float((vol[take]*p[take]).sum())]
            policies[k+"/"+w] = records
    joint = (g<=thresholds["generation_p10_mwh"]) & (p>=thresholds["price_p90_gbp_per_mwh"])
    return dict(date=day["date"], keys=keys, G_mwh=g.tolist(), P_gbp_mwh=p.tolist(), policies=policies,
                quadrants=quadrants, joint_slots=int(joint.sum()), negative_slots=int((p<0).sum()),
                zero_basis_slots=int(np.count_nonzero(np.asarray(day["basis"])==0)),
                price_equal_strike_slots=int((p==70).sum()), gross_market_magnitude=float(np.abs(p*g).sum()))


def statistics(values, weight):
    """Policies in final axis. Sort across days including a fractional boundary day."""
    v = np.asarray(values)
    n = v.shape[-2]
    if not n or not np.isfinite(v).all():
        raise ValueError("Expected finite, nonempty paired observations")
    whole, remainder = divmod(n, 20)
    pos = n-whole-1
    losses = np.partition(-v, pos, axis=-2)
    var = losses[..., pos, :]
    es = (20*losses[..., pos+1:, :].sum(axis=-2) + remainder*var)/n
    mean = v.mean(axis=-2)
    return np.stack((mean, es, mean-weight*es, var), axis=-1)


METRICS = ("mean_revenue","es_loss","utility","var_loss")


def paired(points):
    return {a+" minus "+b: dict(zip(METRICS[:3], (points[i,:3]-points[j,:3]).tolist()))
            for (i,a),(j,b) in combinations(enumerate(POLICIES),2)}


def intervals(values, present, split, block, weight):
    ix = bootstrap_indices(len(present), block, split)
    stats = []
    for group in np.array_split(ix, 32):
        if present.all():
            stats.extend(statistics(values[group], weight))
        else:
            for r in group:
                idx = r[present[r]]
                if len(idx):
                    stats.append(statistics(values[idx], weight))
    arr = np.stack(stats)
    pairs = {}
    for (i,a),(j,b) in combinations(enumerate(POLICIES),2):
        ci = np.quantile(arr[:,i,:3]-arr[:,j,:3], [.025,.975], axis=0).T
        pairs[a+" minus "+b] = dict(zip(METRICS[:3], ci.tolist()))
    return {"usable_replicates":len(stats), "paired_95":pairs}


def sample(rows, key):
    values = np.array([[r["policies"][key][p]["revenue"] for p in POLICIES] for r in rows])
    stats = statistics(values, float(key.split("/")[1]))
    return dict(days=len(rows), half_hours=sum(len(r["keys"]) for r in rows), tail_day_equivalents=len(rows)/20,
                tail_descriptive=len(rows)<300,
                policies={p:dict(zip(METRICS, s.tolist())) for p,s in zip(POLICIES, stats, strict=True)},
                paired=paired(stats))


def primary_array(rows, dates):
    index = {r["date"]:r for r in rows}
    present = np.array([d in index for d in dates])
    v = np.full((len(dates), len(POLICIES)), np.nan)
    for i,d in enumerate(dates):
        if present[i]:
            v[i] = [index[d]["policies"][PRIMARY][p]["revenue"] for p in POLICIES]
    return v, present


def analyse(rows, split):
    dates = calendar(split)
    if [r["date"] for r in rows] != read(WINDOWS)["eligible_days"][split]:
        raise ValueError("Scored population differs from blind mask")
    v, present = primary_array(rows, dates)
    result = dict(split=split, units="GBP per delivery day", eligible_days=len(rows), calendar_days=len(dates),
                  exclusions=len(dates)-len(rows), bootstrap_freeze=bootstrap_freeze(split), conditions={})
    for key in rows[0]["policies"]:
        data = sample(rows,key)
        for name, rec in data["policies"].items():
            daily = [r["policies"][key][name] for r in rows]
            rec["mean_signed_cashout"] = float(np.mean([d["cashout"] for d in daily]))
            hs = [d["hedge_pct"] for d in daily if d["hedge_pct"] is not None]
            rec["median_hedge_pct"] = float(np.median(hs)) if hs else None
            rec["boundary_share"] = sum(h in (0,100) for h in hs)/len(hs) if hs else None
            rec["forecast_var"] = {m: {"strict_exceedances":sum(-d["revenue"]>d["var_loss"][m] for d in daily),
                                      "ties":sum(-d["revenue"]==d["var_loss"][m] for d in daily)}
                                   for m in daily[0]["var_loss"]}
        result["conditions"][key]=data
    result["bootstrap"]={str(b):intervals(v,present,split,b,.25) for b in BLOCKS}
    result["lag_loss_correlations"]={}
    for i,p in enumerate(POLICIES):
        corrs={}
        for l in (1,7):
            keep=present[:-l]&present[l:]
            a,b=v[:-l,i][keep],v[l:,i][keep]
            corrs[str(l)]=dict(pairs=len(a),r=float(np.corrcoef(a,b)[0,1]) if min(np.std(a),np.std(b))>0 else None)
        result["lag_loss_correlations"][p]=corrs
    neg=[r for r in rows if r["negative_slots"]]
    joint=[r for r in rows if r["joint_slots"]]
    zero=[r for r in rows if r["zero_basis_slots"]==len(r["keys"])]
    ref=lambda r:r["policies"][PRIMARY]["windfor_residual"]["revenue"]
    worst=sorted(rows,key=ref)[:(len(rows)+19)//20]
    mag={r["date"]:r["gross_market_magnitude"] for r in rows}
    windows=[dates[i:i+7] for i in range(len(dates)-6) if all(d in mag for d in dates[i:i+7])]
    largest=max(windows,key=lambda week:sum(mag[d] for d in week))
    groups={"negative_price":neg,"joint_stress":joint,"outside_joint_stress":[r for r in rows if not r["joint_slots"]],
            "all_zero_basis":zero,"reference_worst_days":worst,"exclude_largest_week":[r for r in rows if r["date"] not in largest]}
    groups.update({f"slots_{h}":[r for r in rows if len(r["keys"])==h] for h in (46,48,50)})
    result["stress"]={k: sample(group,PRIMARY) if group else {"days":0} for k,group in groups.items()}
    result["largest_week_dates"]=[largest[0],largest[-1]]
    result["slot_counts"]={k:sum(r[k] for r in rows) for k in ("negative_slots","joint_slots","zero_basis_slots","price_equal_strike_slots")}
    result["quadrants"]={p:{k:np.sum([r["quadrants"][p][k] for r in rows],axis=0).tolist()
                             for k in rows[0]["quadrants"][p]} for p in POLICIES}
    result["quarters"]={}
    def quarter(day):
        d=date.fromisoformat(day)
        return f"{d.year}Q{1+(d.month-1)//3}"
    for label in sorted(set(map(quarter,dates))):
        group=[r for r in rows if quarter(r["date"])==label]
        if not group:
            continue
        data=sample(group,PRIMARY)
        take=np.array([quarter(d)==label for d in dates])
        if take.sum()>=7:
            data["seven_day_primary_ci"]=intervals(v[take],present[take],split+"/"+label,7,.25)["paired_95"]["neural minus windfor_residual"]
        result["quarters"][label]=data
    return result


def score_once(decisions_dir, outcomes_iterator, output_dir, thresholds):
    dest, source = Path(output_dir), Path(decisions_dir)
    dest.mkdir(exist_ok=True, parents=True)
    manifest=read(source/"manifest.json")
    if digest(source/"decisions.jsonl")!=manifest["files_sha256"]["decisions.jsonl"] or thresholds!=manifest["fit_thresholds"]:
        raise ValueError("Frozen decisions or stress thresholds differ")
    ledger=dest/"cashflows.jsonl"
    with ledger.open("xb") as out, (source/"decisions.jsonl").open("rb") as days:
        for line,actual in zip(days,outcomes_iterator,strict=True):
            out.write(canonical_bytes(settle(json.loads(line),actual,thresholds))+b"\n")
    with ledger.open("rb") as f:
        rows=list(map(json.loads,f))
    result=analyse(rows,manifest["split"])
    result["ledger_sha256"]=digest(ledger)
    result["decisions_manifest_sha256"]=digest(source/"manifest.json")
    result["fit_stress_thresholds"]=thresholds
    write(dest/"aggregate.json",result)
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="action",required=True)
    freeze=sub.add_parser("bootstrap")
    freeze.add_argument("--split",choices=("test","validation"),required=True)
    freeze.add_argument("--out",type=Path,required=True)
    val=sub.add_parser("validation")
    for arg in ("decisions","approved-labels","out"):
        val.add_argument("--"+arg,type=Path,required=True)
    args=cli.parse_args()
    if args.action=="bootstrap":
        write(args.out,bootstrap_freeze(args.split))
        return
    m=read(args.decisions/"manifest.json")
    if m["split"]!="validation" or digest(args.approved_labels)!=m["inputs_sha256"]:
        raise ValueError("Validation projection commitment mismatch")
    def outcomes():
        for r in read(args.approved_labels):
            assert r["split"]=="validation"
            g,p=zip(*r["targets"],strict=True)
            yield dict(date=r["date"],delivery_utc=r["delivery_utc"],G_mwh=g,P_gbp_mwh=p)
    score_once(args.decisions,outcomes(),args.out,m["fit_thresholds"])
    print("Validation ledger and aggregates written")

if __name__=="__main__":
    main()
