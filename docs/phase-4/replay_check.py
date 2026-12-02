"""Compare the three immutable predictor outputs of two executions on the same inputs."""
import argparse
import hashlib
import json
from pathlib import Path

FILES = ("decisions.jsonl", "frontiers.jsonl", "scenarios.jsonl")


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def verify(first, second):
    maps, manifests = [], []
    for directory in (first, second):
        manifest = json.loads((directory / "manifest.json").read_bytes())
        digests = {name: sha(directory / name) for name in FILES}
        if digests != manifest["files_sha256"] or manifest["fit_calls"] or manifest["test_target_reads"]:
            raise ValueError("Unverified predictor-only freeze")
        maps.append(digests)
        manifests.append({k: v for k, v in manifest.items() if k != "resources"})
    if manifests[0] != manifests[1] or maps[0] != maps[1]:
        raise ValueError("Predictor replays differ")
    return {
        "schema": "isobar.phase4-deterministic-replay/1",
        "verified": True, "all_match": True, "split": manifests[0]["split"],
        "eligible_days": manifests[0]["eligible_days"], "eligible_slots": manifests[0]["eligible_slots"],
        "inputs_sha256": manifests[0]["inputs_sha256"], "ordered_dates_sha256": manifests[0]["ordered_dates_sha256"],
        "primary_files_sha256": maps[0], "replay_files_sha256": maps[1], "fit_calls": 0, "test_target_reads": 0,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("primary", "replay", "output"):
        p.add_argument("--" + key, required=True, type=Path)
    args = p.parse_args()
    result = verify(args.primary, args.replay)
    with args.output.open("x") as handle:
        json.dump(result, handle, sort_keys=True, indent=2)
        handle.write("\n")
