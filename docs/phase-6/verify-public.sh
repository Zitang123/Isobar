#!/bin/sh
# Reproduce only the public release from frozen artifacts.
set -eu
if [ "$#" -ne 1 ]; then
    echo "Usage: sh docs/phase-6/verify-public.sh /path/to/empty-build-directory" >&2
    exit 2
fi
mkdir -p -- "$1"
out=$(cd -- "$1" && pwd -P)
if [ -n "$(ls -A "$out")" ]; then
    echo "Choose an empty build directory." >&2
    exit 2
fi
cd "$(dirname "$0")/../.."
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -m unittest discover -s tests
sh docs/phase-4/verify-phase4.sh
python3 docs/phase-5/export/verify.py --data docs/phase-5/site/data --access public
python3 docs/phase-5/package.py package --output "$out"
preview=docs/phase-5/preview
cmp "$preview/Decision-Journal.html" "$out/Decision-Journal.html"
cmp "$preview/inventory.json" "$out/inventory.json"
python3 - "$preview/inventory.json" "$out" <<'PY'
import hashlib
import json
import sys
import zipfile
from pathlib import Path

inventory = json.loads(Path(sys.argv[1]).read_bytes())
out = Path(sys.argv[2])
if inventory["access"] != "public" or len(inventory["sha256"]) != 13:
    raise SystemExit("Unexpected public inventory")
for name, expected in inventory["distribution"].items():
    data = (out / name).read_bytes()
    if len(data) != expected["bytes"] or hashlib.sha256(data).hexdigest() != expected["sha256"]:
        raise SystemExit(f"Distribution mismatch: {name}")
with zipfile.ZipFile(out / "ISOBAR-Phase-5-static.zip") as archive:
    if sorted(archive.namelist()) != sorted(inventory["sha256"]):
        raise SystemExit("ZIP member list differs from the public inventory")
    for name, expected_hash in inventory["sha256"].items():
        if hashlib.sha256(archive.read(name)).hexdigest() != expected_hash:
            raise SystemExit(f"ZIP member mismatch: {name}")
print("PASS: reviewed standalone HTML, inventory, ZIP digest and all 13 member hashes")
PY
