"""A real but mislabelled neural record must fail even when every enclosing hash agrees."""

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASE = ROOT / "docs/phase-5"
sys.path.insert(0, str(PHASE / "export"))
from verify import verify_bundle


class JournalProvenanceTest(unittest.TestCase):
    def test_rehashed_neural_entry_is_rejected_as_conventional_permit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "data"
            shutil.copytree(PHASE / "site/data", root)
            self.assertEqual(verify_bundle(root, "public")["individual_paths"], 0)

            def read(path):
                return json.loads((root / path).read_bytes())

            def write(path, data):
                (root / path).write_bytes(data)
                return {
                    "path": path,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }

            def encode(record):
                return (json.dumps(record, sort_keys=True) + "\n").encode()

            release = read("release.json")
            catalog = read(release["manifest"])
            entry = catalog["runs"][0]
            index = read(entry["index"]["path"])
            old = Path(index["provenance"]["path"])
            evidence = read(old)
            model = next(s for s in evidence["sources"] if s["id"] == "model")
            wrong = "docs/phase-3/entry.json"
            model.update(
                url=f"https://github.com/Zitang123/Isobar/blob/{index['study_revision']}/{wrong}",
                sha256=hashlib.sha256((ROOT / wrong).read_bytes()).hexdigest(),
            )
            payload = encode(evidence)
            new = old.with_name(hashlib.sha256(payload).hexdigest() + ".json")
            index["provenance"] = write(str(new), payload)
            (root / old).unlink()
            entry["index"] = write(entry["index"]["path"], encode(index))
            release["sha256"] = write(release["manifest"], encode(catalog))["sha256"]
            write("release.json", encode(release))
            with self.assertRaisesRegex(
                ValueError, "Incorrect research source for role model"
            ):
                verify_bundle(root, "public")
