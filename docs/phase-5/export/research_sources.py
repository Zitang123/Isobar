"""Immutable public research records for the Decision Journal evidence chain."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REV = "dadd0331f70d89ddde1cb6325a77ec411e24d975"
BASE_URL = f"https://github.com/Zitang123/Isobar/blob/{REV}/"
QUALIFICATION = "docs/january-qualification/2026-12-02"
FIT_PERMIT = QUALIFICATION + "/fit-permit.json"
FIT_PERMIT_SHA256 = "9d2b53b78d2d358a44afbb70a8fea78f3258e3ff204e6e2d01ce72d60dd97d87"
RESEARCH_FILES = (
    (
        "model",
        "Signed fit permit for the two conventional baselines, including WINDFOR residual",
        FIT_PERMIT,
    ),
    (
        "baseline-validation",
        "Conventional baseline validation on 90 days",
        QUALIFICATION + "/baseline-validation.json",
    ),
    (
        "neural-entry",
        "Signed entry approval for the neural validation experiment",
        "docs/phase-3/entry.json",
    ),
    (
        "decision",
        "All 101 choices and the committed policy",
        "docs/phase-4/test-audit.json",
    ),
    (
        "forecast",
        "Predictor-only UTC and publication audit",
        "docs/phase-4/predictor-evidence.json",
    ),
    (
        "benchmark",
        "Five-policy common-day ledger aggregate",
        "docs/phase-4/test.json",
    ),
    (
        "review",
        "Independent reproduction of realised cashflows",
        "docs/phase-4/independent-score.json",
    ),
    (
        "validation",
        "Phase 3 neural candidate validation against the conventional baselines",
        "docs/phase-3/validation.json",
    ),
    (
        "rights",
        "Private-research and aggregate rights register",
        "docs/phase-2r/source-policy.json",
    ),
    ("protocol", "Qualified hour-start protocol", "docs/phase-2s/protocol.json"),
)


def research_sources():
    records = []
    for identifier, title, path in RESEARCH_FILES:
        data = (ROOT / path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if identifier == "model":
            permit = json.loads(data)
            if (
                digest != FIT_PERMIT_SHA256
                or permit.get("state") != "SEALED_FOR_PHASE2S_BASELINE_FIT"
            ):
                raise ValueError("Unexpected conventional fit permit")
        records.append(
            {
                "id": identifier,
                "title": title,
                "url": BASE_URL + path,
                "revision": REV,
                "sha256": digest,
                "attribution": "ISOBAR research, derived from Elexon BMRS.",
            }
        )
    return records


def verify_research_sources(sources):
    by_id = {source["id"]: source for source in sources}
    expected = research_sources()
    roles = {"WINDFOR", "FUELHH", "DISEBSP"} | {record["id"] for record in expected}
    if len(by_id) != len(sources) or set(by_id) != roles:
        raise ValueError("Incomplete or duplicate source roles")
    for record in expected:
        if by_id[record["id"]] != record:
            raise ValueError(f"Incorrect research source for role {record['id']}")
