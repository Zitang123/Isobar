"""Execute only the independently approved, single-model retrospective validation."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import numpy as np

from isobar.calendar import cutoff, instant
from isobar.diagnostics import QUANTILES, _rss_gib, score_day
from isobar.neural import fit_neural
from isobar.recovery_models import _couple
from isobar.references import check_block
from isobar.scenarios import Calibration, rng_for
from isobar.signal_freeze import require_signal_permit
from isobar.signal_models import OffsetSnapshotDay, score_offsets, summarise_offsets

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "docs/phase-3"
PRIOR = ROOT / "docs/january-qualification/2026-12-02"
sys.path.insert(0, str(PRIOR.parent))
from run_baselines import aggregate_joint, joint_day, verify_marginal_arrays  # noqa: E402

ANCHOR = "3405c4c55712bdd599b76eb89a2bc1ef37280440a98dcf934b17ec1c916df0d3"
ENTRY = "e531bb13daafadd74d76dafb62aad72fdbf323940eed9baef6261df7d2ce2bda"
GROUPS = ("combined", "offset_0", "offset_30")
ROLES = ("fit", "calibration", "validation")


def checked(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    return raw


def authorized_inputs(args):
    prefit = json.loads(checked(HERE / "prefit.json", args.prefit_sha256))
    for name, digest in prefit["sources"].items():
        checked(ROOT / name, digest)
    receipt = checked(HERE / "entry.json", ENTRY)
    entry = json.loads(receipt)
    checked(PRIOR / "allowed-signers", ANCHOR)
    subprocess.run(
        [
            "ssh-keygen",
            "-Y",
            "verify",
            "-f",
            str(PRIOR / "allowed-signers"),
            "-I",
            "isobar-january-computational-reviewer",
            "-n",
            "isobar.phase3.validation",
            "-s",
            str(HERE / "entry.json.sig"),
        ],
        input=receipt,
        capture_output=True,
        check=True,
    )
    if (
        entry["decision"] != "APPROVE_PHASE3_VALIDATION"
        or entry["test_outcome_access"]
        or tuple(entry["allowed_splits"]) != ROLES
    ):
        raise ValueError("Scope differs from independent neural approval")
    checked(HERE / "protocol.json", entry["protocol_sha256"])
    permit = json.loads(
        checked(args.bundle / "permit.json", entry["conventional_permit_sha256"])
    )
    require_signal_permit(
        permit, trusted_freeze_sha256=entry["conventional_permit_sha256"]
    )
    if set(x.name for x in args.bundle.iterdir()) != {
        "permit.json",
        *(r + ".json" for r in ROLES),
    }:
        raise ValueError("Unexpected files in isolated model bundle")
    if permit["projection_sha256"] != entry["projection_sha256"]:
        raise ValueError("Neural approval and signed input projections differ")
    base = json.loads(
        checked(
            args.baseline / "validation.json",
            entry["baseline_private_validation_sha256"],
        )
    )
    days = {}
    for role in ROLES:
        rows = json.loads(
            checked(args.bundle / (role + ".json"), entry["projection_sha256"][role])
        )
        if [r["date"] for r in rows] != permit["eligible_days"][role] or any(
            r["split"] != role for r in rows
        ):
            raise ValueError("Chronological split mismatch")
        days[role] = [OffsetSnapshotDay.from_mapping(r) for r in rows]
    clocks = [
        cutoff(date.fromisoformat(permit["boundaries"][next_role][0]))
        for next_role in ROLES[1:]
    ]
    for role, clock in zip(
        ROLES, [*clocks, instant(permit["snapshot_utc"])], strict=True
    ):
        check_block(days[role], role, clock)
    return entry, base, days, clocks


def paired(neural, references, dates):
    """Compare on identically dated origins; retain the common day draw for both models."""
    output = {}
    for length in (3, 7, 14):
        n = len(dates)
        starts = rng_for(1733, "validation").integers(
            n - length + 1, size=(2000, (n + length - 1) // length)
        )
        take = (starts[:, :, None] + np.arange(length)).reshape(2000, -1)[:, :n]
        by_model = {}
        for model, baseline in references.items():
            if set(neural) != set(baseline) or set(neural) != set(dates):
                raise ValueError("Unmatched days in paired comparison")
            groups = {}
            for group in GROUPS:
                groups[group] = {}
                for target in ("G", "P"):
                    metrics = {}
                    for metric in ("pinball", "crps", "coverage_0.90", "width_0.90"):
                        x = np.asarray(
                            [
                                neural[d][group][target][metric]
                                - baseline[d][group][target][metric]
                                for d in dates
                            ]
                        )
                        metrics[metric] = {
                            "estimate": float(x.mean()),
                            "paired_95": np.quantile(
                                x[take].mean(axis=1), [0.025, 0.975]
                            ).tolist(),
                        }
                    groups[group][target] = metrics
            by_model[model] = groups
        output[str(length)] = by_model
    return output


def run(args, dest):
    entry, baseline, days, (fit_at, cal_at) = authorized_inputs(args)
    begin = time.monotonic()
    model = fit_neural(days["fit"], fit_at)
    fit_time = time.monotonic() - begin
    if fit_time > 3600 or _rss_gib() > 4:
        raise RuntimeError("Fit exceeded registered resources")
    np.savez_compressed(dest / "fit.npz", **model.artifact_arrays())
    calibration = Calibration.fit(model, days["calibration"], cal_at)
    np.savez_compressed(dest / "calibration.npz", **calibration.artifact_arrays())
    banks = {
        h: calibration.windows(h)
        for h in {len(d.features.keys) for d in days["validation"]}
    }
    train = np.concatenate([d.targets for d in days["fit"]])
    scale = np.array([50.0, max(float(train[:, 1].std()), 1e-6)])
    thresholds = [np.quantile(train[:, 0], 0.1), np.quantile(train[:, 1], 0.9)]
    offsets = {}
    joint = {k: [] for k in GROUPS}
    alt = {k: 0 for k in GROUPS}
    pit = {k: np.zeros((2, 10), dtype=int) for k in GROUPS}
    for day in days["validation"]:
        if time.monotonic() - begin > 14400 or _rss_gib() > 4:
            raise RuntimeError("Validation exceeded registered resources")
        f, y = day.features, day.targets
        margins = model.predict(f)
        bank = banks[len(y)]
        paths = _couple(margins, calibration, bank, f.origin)
        alternate = _couple(margins, calibration, bank, f.origin, seed=1732)
        _, arrays = score_day(margins, calibration, paths, day, scale[1], thresholds)
        verify_marginal_arrays(paths.values, y, arrays["quantiles"], arrays)
        offsets[str(day.day)] = score_offsets(day, paths, arrays)
        pairs = rng_for(1734, day.day).integers(1000, size=(2, 512))
        for k, group in enumerate(GROUPS):
            mask = np.ones(len(y), dtype=bool) if k == 0 else f.offsets == (k - 1) * 30
            joint[group].append(
                joint_day(paths.values[:, mask, :], y[mask], scale, thresholds, pairs)
            )
            other = alternate.values[:, mask, :]
            alt[group] += int(
                (
                    (other[:, :, 0] <= thresholds[0])
                    & (other[:, :, 1] >= thresholds[1])
                ).sum()
            )
            for t in range(2):
                pit[group][t] += np.histogram(
                    arrays["pit_raw"][mask, t], bins=10, range=(0, 1)
                )[0]
        np.savez_compressed(
            dest / (str(day.day) + ".npz"),
            keys=f.keys,
            paths=paths.values,
            donor_indices=paths.donor_indices,
            **arrays,
        )
    dates = [d.day for d in days["validation"]]
    report = {
        "study": "retrospective_validation_neural",
        "entry_sha256": ENTRY,
        "protocol_sha256": entry["protocol_sha256"],
        "prefit_sha256": args.prefit_sha256,
        "counts": {r: len(days[r]) for r in ROLES},
        "test_outcomes_scored": 0,
        "scenario_paths_per_origin": 1000,
        "validation_slots": sum(len(d.targets) for d in days["validation"]),
        "donors": {
            str(h): {"starts": len(b.dates), "fallback": b.fallback}
            for h, b in banks.items()
        },
        "quantiles": QUANTILES.tolist(),
        "pinball_by_quantile": {
            group: {
                target: np.mean(
                    [
                        row[group][target]["pinball_by_level"]
                        for row in offsets.values()
                    ],
                    axis=0,
                ).tolist()
                for target in ("G", "P")
            }
            for group in GROUPS
        },
        "offsets_equal_day": summarise_offsets(offsets, dates),
        "paired_neural_minus_reference": paired(
            offsets, baseline["offsets_by_date"], [str(d) for d in dates]
        ),
        "joint": {k: aggregate_joint(v) for k, v in joint.items()},
        "joint_sensitivity_seed_1732_event_counts": alt,
        "raw_pit_bins_G_P": {k: v.tolist() for k, v in pit.items()},
        "mean_fit_nll_by_epoch": model.epoch_nll.tolist(),
    }
    (dest / "validation.json").write_text(
        json.dumps(report, sort_keys=True, allow_nan=False, indent=2) + "\n"
    )
    hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(dest.iterdir())
    }
    usage = {
        "fit_seconds": fit_time,
        "wall_seconds": time.monotonic() - begin,
        "peak_rss_gib": _rss_gib(),
    }
    if usage["wall_seconds"] > 14400 or usage["peak_rss_gib"] > 4:
        raise RuntimeError("Completed validation exceeded registered resources")
    (dest / "manifest.json").write_text(
        json.dumps({"sha256": hashes, "resources": usage}, sort_keys=True, indent=2)
        + "\n"
    )
    return {
        "hashes": {
            p: hashes[p] for p in ("fit.npz", "calibration.npz", "validation.json")
        },
        "resources": usage,
        "files": len(hashes),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("bundle", "baseline", "output"):
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--prefit-sha256", required=True)
    args = p.parse_args()
    os.umask(0o077)
    if args.output.exists():
        raise FileExistsError("Immutable validation output already exists")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        dest = Path(tmp) / "run"
        dest.mkdir()
        result = run(args, dest)
        os.rename(dest, args.output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
