"""Fixture-only tests of the one-pass settlement and paired calendar resampling."""
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import numpy as np

from isobar.calendar import slots
from isobar.freeze import canonical_bytes

PHASE = Path(__file__).resolve().parents[1]/"docs/phase-4"
sys.path.insert(0,str(PHASE))
import score


class DecisionScores(unittest.TestCase):
    def test_tail_boundary_and_calendar_pairing(self):
        x=np.arange(41,dtype=float)
        revenue=np.column_stack((x,x+12,x,x,x))
        summary=score.statistics(revenue,.25)
        # 41 samples: two complete losses and .05 of the third.
        self.assertAlmostEqual(summary[0,1],(-1-.05*2)/2.05)
        self.assertAlmostEqual(summary[1,2]-summary[0,2],15)
        keep=np.ones(41,bool)
        keep[[5,6,8]]=False
        revenue[~keep]=np.nan
        res=score.intervals(revenue,keep,"fixture",7,.25)
        self.assertEqual(res["usable_replicates"],2000)
        np.testing.assert_allclose(res["paired_95"]["neural minus windfor_residual"]["utility"],[-15,-15])

    def test_signed_settlement_to_immutable_fixture_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"decisions"
            source.mkdir()
            first=date(2025,3,8)
            days=[first+timedelta(days=i) for i in range(40)]
            labels=[str(d) for d in days]
            output=root/"result"
            thresholds={"generation_p10_mwh":5.0,"price_p90_gbp_per_mwh":100.0}
            outcomes=[]
            with (source/"decisions.jsonl").open("wb") as f:
                for i,day in enumerate(days):
                    times=slots(day)
                    n=len(times)
                    picks={model:{str(k):{f"{w:.2f}":dict(hedge_pct=50,contract=[20.0]*n,var_loss=0.0)
                                           for w in score.RISK_WEIGHTS} for k in score.STRIKES} for model in score.MODELS}
                    cf={"none":[0.]*n,"constant":[25.]*n,"full":[40.]*n}
                    fixed_vars={m:{str(k):dict.fromkeys(cf,0.0) for k in score.STRIKES} for m in score.MODELS}
                    f.write(canonical_bytes(dict(date=str(day),keys=[int(t.timestamp()) for t in times],
                            basis=cf["full"],fixed=cf,models=picks,fixed_var_loss=fixed_vars))+b"\n")
                    outcomes.append(dict(date=str(day),delivery_utc=[t.isoformat() for t in times],
                                         G_mwh=[float(i+1)]*n,P_gbp_mwh=[-10.0]*n))
            calendar=root/"calendar.json"
            score.write(calendar,dict(boundaries={"validation":[labels[0],labels[-1]]},eligible_days={"validation":labels}))
            score.write(source/"manifest.json",dict(split="validation",fit_thresholds=thresholds,
                        files_sha256={"decisions.jsonl":hashlib.sha256((source/"decisions.jsonl").read_bytes()).hexdigest()}))
            with patch.object(score,"WINDOWS",calendar):
                result=score.score_once(source,iter(outcomes),output,thresholds)
                with self.assertRaises(FileExistsError):
                    score.score_once(source,iter(outcomes),output,thresholds)
            self.assertEqual(result["stress"]["slots_46"]["days"],1)
            self.assertEqual(result["conditions"][score.PRIMARY]["tail_day_equivalents"],2)
            self.assertEqual(result["bootstrap"]["7"]["paired_95"]["neural minus windfor_residual"]["utility"],[0,0])
            row=json.loads((output/"cashflows.jsonl").read_bytes().splitlines()[0])
            self.assertEqual(row["policies"][score.PRIMARY]["neural"]["revenue"],48*(70*20-10*(1-20)))
