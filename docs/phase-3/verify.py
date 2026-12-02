"""Check the public scientific evidence and phase-scoped signatures without provider data."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PHASE = ROOT / "docs/phase-3"
BASE = ROOT / "docs/january-qualification/2026-12-02"


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def main():
    signer = BASE / "allowed-signers"
    require(
        digest(signer)
        == "3405c4c55712bdd599b76eb89a2bc1ef37280440a98dcf934b17ec1c916df0d3",
        "Reviewer trust anchor changed",
    )
    for evidence, namespace in (
        (BASE / "approval.json", "isobar.phase2s.fit"),
        (PHASE / "entry.json", "isobar.phase3.validation"),
    ):
        principal = load(evidence)["reviewer"]
        subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "verify",
                "-f",
                str(signer),
                "-I",
                principal,
                "-n",
                namespace,
                "-s",
                str(evidence) + ".sig",
            ],
            input=evidence.read_bytes(),
            check=True,
            capture_output=True,
        )
    entry, freeze, scores = [
        load(PHASE / f) for f in ("entry.json", "prefit.json", "validation.json")
    ]
    require(
        digest(BASE / "fit-permit.json") == entry["conventional_permit_sha256"],
        "Conventional permit drift",
    )
    require(
        digest(BASE / "baseline-validation.json") == entry["baseline_summary_sha256"],
        "Conventional score drift",
    )
    require(
        digest(PHASE / "protocol.json") == entry["protocol_sha256"],
        "Neural protocol drift",
    )
    require(
        digest(PHASE / "prefit.json") == scores["prefit_sha256"],
        "Neural source freeze drift",
    )
    for name, sha in freeze["sources"].items():
        require(digest(ROOT / name) == sha, "Pinned source changed: " + name)
    verification = load(PHASE / "verification.json")["common_result"]
    require(
        verification["validation"] == digest(PHASE / "validation.json"),
        "Independent report hash mismatch",
    )
    reproduction = load(BASE / "reproduction.json")
    for run in ("primary", "independent"):
        conventional_run = reproduction[run]
        require(
            conventional_run["file_count"] == 189
            and conventional_run["digest_map"]
            == entry["baseline_artifact_hash_map_sha256"]
            and conventional_run["report_sha"] == entry["baseline_summary_sha256"],
            "Conventional reproduction commitment differs",
        )
        evidence = load(PHASE / "run.json")[run]
        require(
            evidence["map"] == verification["artifact_map_sha256"]
            and evidence["all_match"]
            and evidence["total_reopened"] == 93,
            "Numerical artifacts differed",
        )
    conventional = load(BASE / "baseline-validation.json")
    require(
        scores["test_outcomes_scored"]
        == conventional["test_days_scored"]
        == verification["test_rows_read"]
        == 0,
        "Test isolation evidence differs",
    )
    require(
        scores["validation_slots"] == conventional["validation_slots"] == 4320,
        "Common denominator differs",
    )
    for grid in [
        scores["offsets_equal_day"],
        *conventional["validation_metrics_equal_day"].values(),
    ]:
        require(grid["combined"]["days"] == 90, "Wrong eligible validation dates")
        for target in ("G", "P"):
            for key in (
                "crps",
                "pinball",
                "coverage_0.50",
                "coverage_0.80",
                "coverage_0.90",
            ):
                combined = grid["combined"][target][key]["estimate"]
                half = (
                    sum(
                        grid[g][target][key]["estimate"]
                        for g in ("offset_0", "offset_30")
                    )
                    / 2
                )
                require(abs(combined - half) < 1e-9, "Offset aggregation changed")
    print(
        "PASS: 2 signatures, source freeze, 189-file baseline commitment, 93-file neural commitment, 90 validation days, zero test scores"
    )


if __name__ == "__main__":
    main()
