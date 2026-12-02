"""Independently follow one visible quantile and one manual decision to Phase 4 parents."""
import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/"src"),str(ROOT/"docs/phase-4")]
from isobar.calendar import cutoff
from isobar.recovery_models import _couple
from predict import features, restore


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs",type=Path,required=True)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    hold=read(ROOT/"docs/phase-4/permit.json")
    m=read(ROOT/"docs/january-qualification/2026-12-02/fit-permit.json")
    key="2025-11-01"
    i=24
    case=next(args.data.rglob(key+".json"))
    body=read(case)
    folder=args.inputs/"test"
    parent=hold["reopened_decisions"]["test"]["files_sha256"]
    assert sha(args.inputs/"predictors.json")==body["sources"]["predictors_sha256"]
    def row(name):
        path=folder/name
        assert sha(path)==parent[name]
        with path.open() as f:
            return next(item for line in f if (item:=json.loads(line))["date"]==key)
    signal=next(r for r in read(args.inputs/"predictors.json") if r["date"]==key)
    x=features(signal)
    def before(split):
        return cutoff(date.fromisoformat(m["boundaries"][split][0]))
    model,cal,_=restore("windfor_residual",args.inputs/"primary",before("calibration"),before("validation"))
    # Reconstruct the pre-existing simulation, verify all bytes, and select the empirically ranked draw.
    paths=_couple(model.predict(x),cal,cal.windows(len(x.keys)),x.origin)
    array=np.ascontiguousarray(paths.values,dtype="<f8")
    header=json.dumps({"dtype":"<f8","shape":list(array.shape)},sort_keys=True,separators=(",",":")).encode()
    array_hash=hashlib.sha256(header+b"\n"+array.tobytes()).hexdigest()
    assert array_hash==body["sources"]["scenario_sha256"]==row("scenarios.jsonl")["models"]["windfor_residual"]["paths_sha256"]
    middle=sorted(float(v) for v in paths.values[:,i,0])[499]
    assert middle==body["periods"][i]["generation"]["p50"]
    frozen=row("frontiers.jsonl")["models"]["windfor_residual"]["70"]
    point=body["decision"]["70"]["grid"][51]
    assert frozen["mean_revenue"][51]==point["mean_revenue"] and frozen["es_loss"][51]==point["es_loss"]
    out=dict(status="PASS",date=key,utc=body["periods"][i]["utc"],model="windfor_residual",
             scenario_sha256=array_hash,chart={"sp":25,"quantile":0.5,"order_statistic":500,"paths":1000,"mwh":middle},
             decision={"hedge_pct":51,"strike":70,"mean_gbp_day":point["mean_revenue"],"es_loss_gbp_day":point["es_loss"]},
             frontier_source_sha256=parent["frontiers.jsonl"],public_case_sha256=sha(case),
             fits=0,target_joins=0,scoring_events=0)
    args.out.write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(out))
if __name__=="__main__":
    main()
