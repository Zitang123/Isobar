"""Reissue the reviewed four-date replay using its already frozen display outputs."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from replay import P4, POINTERS, provenance, read, write_catalog
from verify import verify_bundle

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package import checked_data


# The two catalogue commitments independently recorded at the Phase 5 review head.
REVIEWED = {
    "public": "71ab5dc7c81f46ca621f6e986bac529f6b67923215511db8cf6f6540cf3a56f6",
    "local": "966773ca5d0c86c9684e1f1eaaabc042e14595ce0e66aacd48d69f0d785f413e",
}


def rebuild(source, access, destination):
    files, anchor = checked_data(source, access)
    if anchor != REVIEWED[access]:
        raise ValueError(f"Unexpected predecessor catalogue for {access}")

    def frozen(ref):
        return json.loads(files["data/" + ref["path"]])

    index_ref = json.loads(files["data/v1/manifest.json"])["runs"][0]["index"]
    index = frozen(index_ref)
    previous = frozen(index["provenance"])
    context = {
        k: index[k]
        for k in (
            "run_id",
            "study_revision",
            "methodology",
            "snapshot_utc",
            "predictors_sha256",
        )
    }
    permit = read(P4 / "permit.json", POINTERS["permit.json"])
    evidence = provenance(
        context, permit["reopened_decisions"]["test"]["files_sha256"], permit
    )
    if {**previous, "sources": evidence["sources"]} != evidence or previous["sources"][
        :3
    ] != evidence["sources"][:3]:
        raise ValueError("Provenance outside the research source list changed")

    write_catalog(
        destination,
        context,
        access,
        [frozen(d["artifact"]) for d in index["dates"]],
        frozen(index["benchmarks"]),
        evidence,
        index["eligible_dates"],
    )
    current = json.loads((destination / index_ref["path"]).read_bytes())
    if {**current, "provenance": index["provenance"]} != index:
        raise ValueError("Frozen date, benchmark or catalogue metadata changed")
    for ref in [index["benchmarks"], *(day["artifact"] for day in index["dates"])]:
        if (destination / ref["path"]).read_bytes() != files["data/" + ref["path"]]:
            raise ValueError("Frozen payload changed: " + ref["path"])
    return verify_bundle(destination, access)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--public-data", type=Path, required=True)
    cli.add_argument("--local-data", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    os.umask(0o077)
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError(
            "Both editions must be built in a private directory outside the public journal"
        )
    if args.output.exists():
        raise FileExistsError(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        staging = Path(temp) / "editions"
        for mode, source in (("public", args.public_data), ("local", args.local_data)):
            print(json.dumps(rebuild(source, mode, staging / mode), sort_keys=True))
        staging.rename(args.output)


if __name__ == "__main__":
    main()
