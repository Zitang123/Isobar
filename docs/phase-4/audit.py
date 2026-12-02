"""Independent retrospective decision auditor. Run on the isolated custody worker."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from collections import Counter
from datetime import date
from pathlib import Path

from isobar.acquire import once
from isobar.calendar import cutoff, slots
from isobar.freeze import _stamp, canonical_bytes
from isobar.recovery_acquire import plan, receipt_path, reopen, stamp
from isobar.recovery_data import energy, select
from isobar.signal_data import coordinate

ROOT = Path(__file__).resolve().parents[2]
JAN = ROOT / "docs/january-qualification/2026-12-02"
PHASE = ROOT / "docs/phase-4"
PHASE3 = ROOT / "docs/phase-3"
PHASE3_COMMIT = "1e6fe92beec5eff4531713dd0196f67c01265f27"
FIT_PERMIT = "9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87"
WINDOWS = "7ebf91256f4b1b64db4f54908451d7b5183e4db38630a2d98c06b49fb46a2591"
ANCHOR = "8c5c525ad50e180493b23d8c40c44e6ec6dc350f52291053ff7139e2f4f9a6e8"
NAMESPACE = "isobar.phase4.test-score"
REVIEWER = "isobar-phase4-computational-reviewer"
RUN = "isobar-v1-phase4-1e6fe92-holdout-01"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def verified_json(path, expected):
    raw = Path(path).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, "Commitment differs: " + Path(path).name)
    return json.loads(raw)


def write(path, value):
    once(path, canonical_bytes(value))


class Custody:
    """Reopen original receipts against signed blind freeze. Source selection is explicit."""

    def __init__(self, store, bundle):
        self.store = Path(store)
        self.bundle = Path(bundle)
        permit = verified_json(JAN / "fit-permit.json", FIT_PERMIT)
        self.windows = verified_json(JAN / "windows.json", WINDOWS)
        self.dates = self.windows["eligible_days"]["test"]
        require(self.dates == permit["eligible_days"]["test"] and len(self.dates) == len(set(self.dates)) == 365,
                "Frozen common test dates differ")
        parents = permit["parent_sha256"]
        self.manifest = verified_json(bundle / "raw_manifest.json", parents["raw_manifest"])
        calendar = verified_json(bundle / "audit_calendar.json", parents["audit_calendar"])
        require(calendar["search"] == self.windows, "Private and public blind search differ")
        self.calendar = {r["day"]: r for r in calendar["days"]}
        features = verified_json(bundle / "features.json", parents["features"])
        self.lineage = verified_json(bundle / "lineage.json", features["offset_lineage_sha256"])
        self.requests = {}
        for source, receipts in self.manifest["receipt_sha256"].items():
            group = [r for r in plan(True) if r["source"] == source]
            require(len(group) == len(receipts), "Receipt count differs")
            self.requests[source] = list(zip(group, receipts))
        self.opened = set()
        self.target_source_days = 0

    def select_source(self, label, source):
        matching = [(r, sha) for r, sha in self.requests[source] if r["first"] <= label <= r["last"]]
        require(len(matching) == 1, "Expected exactly one covering receipt")
        request, expected = matching[0]
        require(digest(receipt_path(self.store, request)) == expected, "Raw request receipt differs")
        packet = reopen(self.store, request)
        self.opened.add((source, request["id"]))
        result, details = select(date.fromisoformat(label), source, packet)
        require(details["missing_native_keys"] == 0, "Incomplete qualified delivery day")
        return result


def project_predictors(custody, out):
    projected = []
    counts = Counter()
    ordered = hashlib.sha256()
    for label in custody.dates:
        day = date.fromisoformat(label)
        times = slots(day)
        keys = list(map(stamp, times))
        require(custody.calendar[label]["eligible_utc"] == keys, "Blind UTC keys differ")
        source = custody.select_source(label, "WINDFOR")
        trace, values = [], []
        for t in times:
            k, offset = coordinate(t)
            f = source[k]
            require(f.key == k and f.version <= cutoff(day), "As-of provenance failed")
            row = [stamp(t), stamp(k), offset, _stamp(f.version), f.row_sha256, f.body_sha256, f.index]
            trace.append(row)
            values.append(f.value)
            ordered.update((_stamp(t) + "\n").encode())
        require(trace == custody.lineage[label], "Feature lineage differs from fit-permit parent")
        counts[len(times)] += 1
        projected.append(dict(date=label, delivery_utc=keys, native_start_utc=[r[1] for r in trace],
                              offset_minutes=[r[2] for r in trace], publish_utc=[r[3] for r in trace],
                              signal_version=[r[4] for r in trace], signal_mw=values))
    key_hash = ordered.hexdigest()
    require(key_hash == custody.windows["ordered_utc_key_sha256"]["test"], "Ordered UTC digest differs")
    require(all(s == "WINDFOR" for s, _ in custody.opened), "Unexpected source read")
    write(out / "predictors.json", projected)
    evidence = dict(status="PASS", evidence_class="private archived forecast-only projection",
                    source="WINDFOR", frozen_fit_permit_sha256=FIT_PERMIT, windows_sha256=WINDOWS,
                    dates_sha256=hashlib.sha256(canonical_bytes(custody.dates)).hexdigest(),
                    ordered_utc_key_sha256=key_hash, predictors_sha256=digest(out / "predictors.json"),
                    days=len(projected), slots=sum(h*n for h, n in counts.items()), days_by_slots=dict(counts),
                    first=custody.dates[0], last=custody.dates[-1], unique_verified_forecast_receipts=len(custody.opened),
                    test_target_body_reads=0, test_scoring_events=0)
    write(out / "predictor-evidence.json", evidence)
    return evidence


def test_outcomes(custody, dates):
    """Sole target-value reader. The join entrypoint authorises and consumes the event first."""
    require(dates == custody.dates, "Refusing partial, reordered or additional dates")
    for label in dates:
        by_source = [custody.select_source(label, s) for s in ("FUELHH", "DISEBSP")]
        keys = slots(date.fromisoformat(label))
        for field, group in zip(("wind_version_utc", "price_version_utc"), by_source):
            require([_stamp(group[k].version) for k in keys] == custody.calendar[label][field],
                    "Target version differs from historical blind qualification")
        wind, price = by_source
        custody.target_source_days += 1
        yield dict(date=label, delivery_utc=list(map(stamp, keys)),
                   G_mwh=[energy(wind[k].value) for k in keys],
                   P_gbp_mwh=[price[k].value for k in keys])


def audit_models(baseline, neural):
    """Independently resolve authenticated model maps and reopen each fit and calibration."""
    anchors = {
        "windfor_residual": (baseline, "files_sha256", "windfor_residual/", read(PHASE3 / "entry.json")["baseline_artifact_hash_map_sha256"], 189),
        "neural": (neural, "sha256", "", read(PHASE3 / "verification.json")["common_result"]["artifact_map_sha256"], 93)
    }
    report = {}
    for name, (folder, field, prefix, frozen, count) in anchors.items():
        entries = read(folder / "manifest.json")[field]
        require(len(entries) == count and hashlib.sha256(canonical_bytes(entries)).hexdigest() == frozen,
                "Unknown model artifact map")
        artifacts = {}
        for filename in ("fit.npz", "calibration.npz"):
            key = prefix + filename
            actual = digest(folder / key)
            require(actual == entries[key], "Frozen fit or calibration bytes differ")
            artifacts[filename] = actual
        report[name] = {"map_sha256": frozen, "map_members": count, "reopened_sha256": artifacts}
    return {"status": "PASS", "models": report}


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    cmd = sub.add_parser("predict")
    for arg in ("raw", "bundle", "out"):
        cmd.add_argument("--" + arg, required=True, type=Path)
    m = sub.add_parser("models")
    for arg in ("baseline", "neural", "out"):
        m.add_argument("--" + arg, required=True, type=Path)
    args = p.parse_args()
    if args.action == "models":
        result = audit_models(args.baseline, args.neural)
        write(args.out, result)
        print(json.dumps(result, sort_keys=True))
    if args.action == "predict":
        out = args.out.resolve()
        require(out.is_relative_to((ROOT / "var/private-runs").resolve()), "Private output directory required")
        result = project_predictors(Custody(args.raw, args.bundle), out)
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
