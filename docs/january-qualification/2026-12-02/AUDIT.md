# Independent archive qualification, 2 December 2026

The registered v1.2 study qualified for **conventional validation**. The independent computational reviewer issued an Ed25519 signature for one exact candidate. A second full replay from the raw corpus verified the permit before the three modelling projections were released. No human sign-off is claimed. [Fit permit](fit-permit.json) · [Approval receipt](approval.json) · [Detached signature](approval.json.sig) · [Public verifier key](allowed-signers)

## Source and calendar evidence

| Item | Observed result |
|---|---|
| Pinned snapshot | 1,363 verified receipts and 117,608,680 bytes. There were 1,358 direct HTTP receipts and five reused price receipts. Close was 2026-12-02 10:21:15.625 UTC. |
| Publication and version selection | 562,537 WINDFOR records, 50,832 FUELHH records and 50,832 DISEBSP records. The as-of selector excluded 231,273 WINDFOR rows after the relevant D−1 cutoff. Every delivery key retained an exact, unambiguous pre-cutoff native forecast, a wind version and a price version. |
| Calendar | All 1,059 mature days from 1 January 2024 to 24 November 2026 contained complete joint keys. Each offset supplied 25,416 half-hours. The three spring changes had 46 slots and the three autumn changes had 50. |
| Window search | The two layouts anchored on 24 November 2026 intersected a previously exposed test date. The next anchor, 31 October 2026, admitted the preferred 365-day test. The reviewer independently reconstructed the actual eligible day and slot counts for all three attempts. |
| Lineage | Direct row reselection at both offsets on 29 seeded, DST and source-transition days reproduced the forecast publication, source row/body hashes and index, UTC coordinate and both target version clocks. The privileged freeze separately replayed source keys, admissible versions, identity and model-side values over the entire archive. |
| Donor support | Validation contains 48-slot days. The calibration bank supplied 179 distinct exact-length starts, exceeding the minimum of 100. |
| Isolation | The model VM had a separate filesystem, no public routes, no archive mount and a deny-all network policy before signing. The release contained the permit plus three stage projections. The test range supplied eligibility flags and dates only. |
| Limits | DISEBSP provides an indicative price and its creation time. Historical first publication and the original D+7 version remain unproven. The generation target is a hypothetical fixed share of transmission-metered wind. |

[Source and DST totals](archive-qualification.json) · [Independent seeded checks](independent-audit.json) · [Full window attempts and actual date lists](windows.json) · [Worker isolation](modeller-isolation.json) · [Elexon licence](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/) · [Wind forecast](https://bmrs.elexon.co.uk/wind-generation) · [Operational wind outturn](https://bmrs.elexon.co.uk/generation-by-fuel-type) · [Indicative system price](https://bmrs.elexon.co.uk/system-prices)

| Role | Eligible calendar days | Complete half-hours | Version deadline (UTC) |
|---|---|---:|---|
| Fit | 1 Jan 2024–10 Jan 2025, 376 of 376 | 18,048 | 18 Jan 2025, 10:00 |
| Calibration | 19 Jan–17 Jul 2025, 180 of 180 | 8,638 | 25 Jul 2025, 09:00 |
| Validation | 26 Jul–23 Oct 2025, 90 of 90 | 4,320 | Frozen snapshot |
| Blind test | 1 Nov 2025–31 Oct 2026, 365 of 365 | 17,520 eligibility keys | Frozen snapshot |

Each adjacent pair of roles is separated by eight whole guard days. The held-out year remains sealed. The role-specific clocks admitted every selected label version in both fit and calibration.

## Exact verification

The acquisition VM used GitHub main `b7efa7d8564e6357d87e66dcaa0b180a6b453588`, CPython 3.13.18, NumPy 2.3.4 and SciPy 1.17.1. The two commands below ran from the checkout root in 31.320 seconds with exit 0. The first prepared private inputs and independently replayed the registered freeze against them. The second recalculated each attempted window's counts and checked seeded native row selections directly from provider JSON. The public hash commitments in the candidate bind the private inputs.

~~~sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
.venv/bin/python docs/january-qualification/audit.py \
  --store var/raw/v1_2/london-direct-20261202 --old var/raw/v1_1/study-20261201 \
  --out var/private-runs/january-20261202/auditor --closed-utc 2026-12-02T10:21:15.625Z
.venv/bin/python docs/january-qualification/review.py \
  --store var/raw/v1_2/london-direct-20261202 --bundle var/private-runs/january-20261202/auditor
~~~

The original cloud image lacked `ssh-keygen`. Its first receipt-verification call refused approval. Ubuntu's signed `openssh-client` package 1:10.2p1-2ubuntu3.8 supplied the verifier. The full bundle and its signed replay then exited 0 in 19.875 seconds. The computational reviewer's private key was created outside the checkout. Only its public verification rule is shared. These commands independently check the published signature and four public evidence commitments from the checkout root.

~~~sh
D=docs/january-qualification/2026-12-02
ssh-keygen -Y verify -f "$D/allowed-signers" -I isobar-january-computational-reviewer \
  -n isobar.phase2s.fit -s "$D/approval.json.sig" < "$D/approval.json"
PYTHONPATH=src python3 - "$D" <<'PY'
import hashlib, json, sys
from pathlib import Path
from isobar.signal_freeze import require_signal_permit
d = Path(sys.argv[1]); digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
review = json.loads((d / "approval.json").read_bytes())
permit = json.loads((d / "fit-permit.json").read_bytes())
assert digest(d / "allowed-signers") == "3405c4c55712bdd599b76eb89a2bc1ef37280440a98dcf934b17ec1c916df0d3"
assert review["candidate_sha256"] == permit["candidate_sha256"]
assert permit["signed_review"]["receipt_sha256"] == digest(d / "approval.json")
for name, expected in review["observed_checks"].items():
    assert digest(d / name) == expected
print(require_signal_permit(permit, trusted_freeze_sha256="9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87"))
PY
~~~

To reverify privately, copy the published `approval.json`, `approval.json.sig`, `allowed-signers` and the byte-identical `fit-permit.json` (named `permit.json`) into the auditor bundle. Run the following with the reproduced bundle's pinned checkout, private archive and Python environment.

~~~sh
PYTHONPATH=src:docs/january-qualification .venv/bin/python - <<'PY'
from pathlib import Path
from review import verify_signed
p = Path("var/private-runs/january-20261202/auditor")
print(verify_signed(p, p/"approval.json", p/"approval.json.sig", p/"allowed-signers",
    "1d5070c997a8df5befe9ece2487c29ef4f0a0510c0f03fe5a35ca37156cbc2a7",
    "3405c4c55712bdd599b76eb89a2bc1ef37280440a98dcf934b17ec1c916df0d3"))
PY
~~~

| SHA-256 commitment | Digest |
|---|---|
| Manifest of primary source receipts | `d8113b018cf1539463908691493004a7ec1f40eda8ccbefc4dff1bf2a18db1eb` |
| Reviewed candidate | `eae8b5ff133de9059ff557ed1208b041172c0578b472dfc90551895269a18111` |
| Approved canonical freeze | `9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87` |

Contains BMRS data © Elexon Limited copyright and database right 2026.

**CEO Action** — None required.
