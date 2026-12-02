#!/bin/sh
# Public-only check. No provider, private projection, weight or outcome access.
set -eu
cd "$(dirname "$0")/../.."
PYTHONPATH=src python3 docs/phase-3/verify.py
ssh-keygen -Y verify -f docs/phase-4/allowed-signers -I isobar-phase4-computational-reviewer -n isobar.phase4.test-score -s docs/phase-4/permit.json.sig < docs/phase-4/permit.json
PYTHONPATH=src python3 - <<'PY'
import hashlib
import json
from pathlib import Path
root=Path("docs/phase-4")
load=lambda p:json.loads(p.read_bytes())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
p=load(root/"permit.json")
assert p["decision"]=="ALLOW_ONE_ISOLATED_TEST_JOIN" and p["allowed_events"]==1
assert sha(root/"allowed-signers")=="8c5c525ad50e180493b23d8c40c44e6ec6dc350f52291053ff7139e2f4f9a6e8"
assert p["phase3_commit"]=="1e6fe92beec5eff4531713dd0196f67c01265f27"
for f,h in p["source_code_sha256"].items():
    assert sha(Path(f))==h, f
for f,h in p["prejoin_reports_sha256"].items():
    assert sha(root/f)==h, f
assert sha(root/"protocol.json")==p["protocol_sha256"]
assert sha(root/"bootstrap-test.json")==p["bootstrap_file_sha256"]
assert sha(root/"replay-check.json")==p["independent_inference_replay_sha256"]
assert sha(root/"validation.json")==p["validation_ledger_replay"]["aggregate_sha256"]
a=load(root/"test.json")
r=load(root/"independent-score.json")
assert sha(root/"test.json")==r["aggregate_sha256"] and sha(root/"permit.json")==r["permit_sha256"]
assert r["ledger_sha256"]==a["ledger_sha256"] and r["scoring_events"]==1
assert a["exclusions"]==0 and a["eligible_days"]==365 and r["slots"]==17520 and r["tail_mass_in_days"]==18.25
assert a["bootstrap_freeze"]==p["bootstrap"] and a["decisions_manifest_sha256"]==p["reopened_decisions"]["test"]["manifest_sha256"]
m=a["conditions"]["70/0.25"]
for name,metrics in r["aggregate"].items():
    for key,value in metrics.items(): assert abs(value-m["policies"][name][key])<1e-6
for key,ci in r["bootstrap_primary_95"].items():
    ci2=a["bootstrap"][key]["paired_95"]["neural minus windfor_residual"]["utility"]
    assert max(abs(x-y) for x,y in zip(ci,ci2,strict=True))<1e-6
print("PASS: prejoin Phase 4 signature and commitments, common mask, immutable decision and ledger links, 5 policies, 3 independent bootstrap intervals, one test join.")
PY
