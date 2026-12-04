"""Exercise the public journal with keyboard input and inspect Chromium's accessibility tree."""
import argparse
import hashlib
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def tab_to(page, selector):
    for _ in range(110):
        if page.evaluate("s => document.activeElement.matches(s)", selector):
            return
        page.keyboard.press("Tab")
    raise AssertionError(f"Unreachable by Tab: {selector}")


def exposed_roles(cdp):
    nodes = cdp.send("Accessibility.getFullAXTree")["nodes"]
    return [node["role"]["value"] for node in nodes if not node.get("ignored")]


def main(file, output):
    checks = {}
    with sync_playwright() as pw, pw.chromium.launch(channel="chromium") as browser:
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.goto(file.resolve().as_uri())
        page.locator("#views[data-state=ready]").wait_for()
        cdp = page.context.new_cdp_session(page)
        for name in ("overview", "forecast", "scenarios", "decision", "benchmarks", "evidence"):
            tab_to(page, "#menu")
            if page.locator("#menu").get_attribute("aria-expanded") != "true":
                page.keyboard.press("Enter")
            navigation = exposed_roles(cdp).count("navigation")
            assert navigation >= 1
            tab_to(page, f"#sections a[href*='/{name}']")
            page.keyboard.press("Enter")
            page.wait_for_function(
                "s => document.title.toLowerCase().startsWith(s) && document.querySelector('#views').dataset.state === 'ready'",
                arg=name,
            )
            assert page.locator("#menu").get_attribute("aria-expanded") == "false"
            if name == "decision":
                tab_to(page, "#hedge")
                page.keyboard.press("Home")
                page.keyboard.press("ArrowRight")
                assert page.locator("#hedge").input_value() == "1"
                assert "Manual preview" in page.locator("#views").inner_text()
            tab_to(page, "details.values summary")
            page.keyboard.press("Enter")
            assert page.locator("details.values[open]").count() >= 1
            roles = exposed_roles(cdp)
            assert "heading" in roles and "main" in roles
            if name != "evidence":
                assert "table" in roles
            checks[name] = {
                "keyboard_section_reached": True,
                "expanded_details": True,
                "expanded_navigation": navigation,
                "main": roles.count("main"),
                "tables": roles.count("table"),
            }
            tab_to(page, "#menu")
        result = {
            "status": "PASS",
            "browser": browser.version,
            "public_html_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
            "mode": "Public standalone, no pointer input",
            "checks": checks,
            "assistance": "Automated Chromium accessibility tree inspection. Human assistive-technology testing remains unmeasured.",
        }
        output.write_text(json.dumps(result, indent=2) + "\n")
        print("PASS", len(checks), "keyboard routes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    main(args.html, args.out)
