"""Check links, scope labels, template constraints and the published fixture by direct summation."""
import ast
import json
import re
from math import cos, pi, sin
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


def check_documents():
    required = ["TECHNICAL.md", "VISUAL.md", "PHASE-0-RECHECK.md", "RESEARCH-PROTOCOL.md", "ACCEPTANCE.md", "HANDOVER.md"]
    checked = 0
    for name in required:
        document = ROOT / name
        for target in re.findall(r"\]\(([^)\s]+)\)", document.read_text()):
            if target.startswith(("https://", "http://", "#")):
                continue
            assert (document.parent / target.split("#")[0]).exists(), (name, target)
            checked += 1
    for path in ROOT.rglob("*.py"):
        ast.parse(path.read_text(), filename=str(path))
    return checked


def check_exports():
    exports = list((ROOT / "mockups").glob("*.svg"))
    expected = {f"b-{screen}-{viewport}.svg" for screen in ("overview", "forecast", "scenarios", "decision", "benchmarks", "evidence")
                for viewport in ("desktop", "narrow")} | {"a-terminal.svg", "b-exceptions.svg"}
    assert {p.name for p in exports} == expected
    ns = {"s": "http://www.w3.org/2000/svg"}
    for path in exports:
        xml = ElementTree.parse(path)
        labels = [t.text for t in xml.findall(".//s:text", ns)]
        assert "ILLUSTRATIVE—NOT MODEL OUTPUT" in labels, path
        assert not xml.findall(".//s:script", ns), path
        if "benchmarks" in path.name:
            assert labels.count("Unscored") == 4
    return len(exports)


def check_design_fixture():
    # Four explicit paired paths. Use period-by-period arithmetic, independent of the SVG verifier's closed form.
    paths = [(8, .35, 160, .80), (18, .90, 55, .50), (22, 1.10, 5, .55), (28, 1.40, -20, .65)]
    rows = []
    for h_int in range(101):
        h = h_int / 100
        totals = []
        for g, a, p, b in paths:
            total = 0
            for i in range(48):
                theta = 2 * pi * i / 48
                d, e = 3 * sin(theta) - 1.5 * cos(2 * theta), 12 * sin(theta + .6)
                generation, contract, price = g + a * d, h * (20 + d), p + b * e
                assert 0 <= generation <= 50 and 0 <= contract <= 50
                total += 70 * contract + price * (generation - contract)
            totals.append(total)
        mean, es = sum(totals) / 4, -min(totals)
        rows.append((mean - .25 * es, h_int, mean, es))
    best_score = max(row[0] for row in rows)
    _, hedge, mean, es = next(r for r in rows if best_score - r[0] <= .01)
    assert hedge == 51 and abs(mean - 31804.924318) < .000001 and abs(es + 17284.724484) < .000001
    return hedge, mean, es


def check_protocol():
    template = json.loads((ROOT / "protocol-template.json").read_text())
    rules = template["immutable_rules"]
    assert rules["test_date_overlap_with_preexposed_outcomes_max"] == 0
    assert "2025-01-15" in rules["known_exposed_days_minimum"]
    assert rules["test_days_fallback"] * .05 < rules["confirmatory_min_loss_tail_day_equivalents"]
    assert rules["test_days_preferred"] * .95 * .05 >= rules["confirmatory_min_loss_tail_day_equivalents"]
    assert len(set(rules["seeds"].values())) == len(rules["seeds"])
    assert not rules["synthetic"]["augmentation_default"] and not rules["synthetic"]["synthetic_headline_evaluation_allowed"]
    assert all(v is None for key in ("freeze_before_fit", "freeze_before_test_scoring", "after_single_unsealing")
               for v in template[key].values())


if __name__ == "__main__":
    print(f"{check_documents()} local document links resolve; Python syntax passes")
    print(f"{check_exports()} static SVGs carry fixture labels; both benchmark views withhold all scores")
    print("Direct sum over 101 hedges and 4×48 constructed outcomes: h=%d%%, mean=%.6f, loss ES=%.6f" % check_design_fixture())
    check_protocol()
    print("Protocol exposure, sample-size, seed, synthetic and unfilled approval fields pass")
