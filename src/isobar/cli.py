"""Explicit auditor-side probe and modeller-side validation entry points."""

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from .acquire import acquire, encode, once, sha
from .calendar import cutoff
from .freeze import require_fit_permit
from .preflight import probe_report, feature_audit

SPLITS = ("fit", "calibration", "validation")


def verified_json(path, digest):
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError("projection manifest or bytes changed: " + path.name)
    return json.loads(data)


def validate(freeze_file, trusted, projection, output):
    freeze = json.loads(Path(freeze_file).read_bytes())
    require_fit_permit(freeze, trusted_freeze_sha256=trusted)
    # Only the three model-side files in a separate projection root are addressable.
    # The signed transform parent commits these bytes, ordered dates and feature rules.
    base = Path(projection)
    fields = freeze["freeze_before_fit"]
    manifest = verified_json(
        base / "model-inputs.json",
        fields["transform_feature_and_model_manifests_sha256"],
    )
    registry = verified_json(
        base / "eligible.json", fields["ordered_eligible_days_keys_sha256"]
    )
    bounds = fields["actual_fit_guard_calibration_validation_test_ranges"]
    projections = {}
    if set(manifest["split_projection_sha256"]) != set(SPLITS):
        raise ValueError("unexpected model-side split")
    for split in SPLITS:
        artifact = base / (split + ".json")
        if artifact.is_symlink():
            raise ValueError("unexpected projection symlink")
        rows = verified_json(artifact, manifest["split_projection_sha256"][split])
        if (
            any(row["split"] != split for row in rows)
            or [r["date"] for r in rows] != registry["days"][split]
        ):
            raise ValueError("projection differs from frozen common calendar")
        projections[split] = rows
    # Set the budget before the numerical libraries are loaded by this CLI.
    for key in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ):
        os.environ[key] = "1"
    from .diagnostics import run_validation

    return run_validation(
        *[projections[s] for s in SPLITS],
        fit_asof_utc=cutoff(date.fromisoformat(bounds["calibration"][0])).isoformat(),
        calibration_asof_utc=cutoff(
            date.fromisoformat(bounds["validation"][0])
        ).isoformat(),
        output_dir=output,
        scope="qualified_historical_validation",
        freeze_id=trusted,
        expected_validation_dates=registry["days"]["validation"],
        validation_start=bounds["validation"][0],
        approved_freeze=freeze,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="isobar")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("probe", "audit", "features"):
        p = sub.add_parser(name)
        p.add_argument(
            "--plan", type=Path, default=Path("docs/phase-2/preflight-requests.json")
        )
        p.add_argument("--raw", type=Path, default=Path("var/raw"))
        p.add_argument("--snapshot", required=True)
        if name == "probe":
            p.add_argument("keys", nargs="+")
        else:
            p.add_argument("--output", type=Path, required=True)
    p = sub.add_parser("assess")
    p.add_argument("--review-dir", default="docs/phase-2")
    p.add_argument("--blueprint", default="docs/blueprint")
    p.add_argument("--output", required=True)
    p = sub.add_parser("validate")
    p.add_argument("--freeze", required=True)
    p.add_argument(
        "--trusted-digest",
        required=True,
        help="independent auditor's canonical approved digest",
    )
    p.add_argument("--projection", required=True)
    p.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "assess":
            from .assessment import blocked_assessment

            _, frozen = blocked_assessment(args.review_dir, args.blueprint, args.output)
            print(frozen["state"])
        elif args.command == "validate":
            validate(args.freeze, args.trusted_digest, args.projection, args.output)
        else:
            plan = json.loads(args.plan.read_bytes())
            if args.command == "probe":
                result = acquire(args.raw, args.snapshot, plan, args.keys)
                print(json.dumps(result, sort_keys=True))
                return int(bool(result["failures"]))
            reporter = feature_audit if args.command == "features" else probe_report
            once(args.output, encode(reporter(args.raw, args.snapshot, plan)))
        return 0
    except (OSError, ValueError, KeyError, PermissionError) as exc:
        print("BLOCKED:", exc, file=sys.stderr)
        return 2
