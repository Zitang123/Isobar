"""Check source links through the rendered Forecast and Benchmarks trace controls."""

import argparse
import hashlib
from pathlib import Path

from playwright.sync_api import sync_playwright

PHASE = Path(__file__).resolve().parents[1]
ROOT = PHASE.parents[1]
REV = "dadd0331f70d89ddde1cb6325a77ec411e24d975"
PREFIX = f"https://github.com/Zitang123/Isobar/blob/{REV}/"
FIT = "docs/january-qualification/2026-12-02/fit-permit.json"
BASELINES = "docs/january-qualification/2026-12-02/baseline-validation.json"
HOLDOUT = "docs/phase-4/test.json"
NEURAL = "docs/phase-3/validation.json"


def evidence_links(browser, edition, *, live=False):
    with browser.new_context() as context:
        page = context.new_page()

        def check_link(link, path):
            url = PREFIX + path
            assert link.get_attribute("href") == url
            source = (ROOT / path).read_bytes()
            if not live:
                context.route(
                    url,
                    lambda route: route.fulfill(
                        content_type="application/json", body=source
                    ),
                )
            with context.expect_page() as opened:
                link.click()
            popup = opened.value
            popup.wait_for_url(url, wait_until="domcontentloaded")
            if live:
                assert Path(path).name in popup.locator("body").inner_text()
            else:
                received = popup.evaluate("""async () => {
                    const response = await fetch(location.href);
                    const digest = await crypto.subtle.digest("SHA-256", await response.arrayBuffer());
                    return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
                }""")
                assert received == hashlib.sha256(source).hexdigest()
            popup.close()
            if not live:
                context.unroute(url)
            return hashlib.sha256(source).hexdigest()

        def source_card(path):
            return page.locator("article.source-item").filter(
                has=page.locator(f'a[href="{PREFIX + path}"]')
            )

        observations = {}
        for screen, trace, path in (
            ("forecast", "Trace the forecast value", FIT),
            ("benchmarks", "Trace the held-out result", HOLDOUT),
        ):
            page.goto(edition + "#/" + screen + "?date=2025-11-01")
            page.get_by_role("link", name=trace).click()
            page.wait_for_selector("#views[data-state=ready] .trace-source a")
            direct = page.locator(".trace-source a")
            assert (
                "two conventional baselines"
                if screen == "forecast"
                else "common-day ledger"
            ) in direct.inner_text()
            digest = check_link(direct, path)
            assert digest in source_card(path).inner_text()
            if screen == "forecast":
                support = source_card(BASELINES)
                assert "Conventional baseline validation" in support.inner_text()
            else:
                assert (
                    "Five frozen policies · common 365-day holdout"
                    in page.locator("#views").inner_text()
                )
                neural = source_card(NEURAL)
                assert "Phase 3 neural candidate validation" in neural.inner_text()
                observations["neural_validation"] = check_link(
                    neural.get_by_role("link"), NEURAL
                )
            observations[screen] = digest
        return observations


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--public-html", required=True, type=Path)
    args = cli.parse_args()
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        print(evidence_links(browser, args.public_html.resolve().as_uri(), live=True))
