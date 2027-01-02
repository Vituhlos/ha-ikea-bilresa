"""Run after build.py with Python Playwright and its Chromium installed."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

PREVIEW = Path(__file__).parent / "out" / "index.html"
PREVIEW_URL = "http://bilresa.test/"


def main() -> None:
    with sync_playwright() as playwright, TemporaryDirectory() as output:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(accept_downloads=True)
            page.route("**/*", lambda route: route.abort())
            page.route(PREVIEW_URL + "**", lambda route: route.fulfill(path=PREVIEW))
            page.goto(PREVIEW_URL + "?open=wheel-living&view=diagnostics")
            start = page.get_by_role("button", name="Start recording")
            stop = page.get_by_role("button", name="Stop recording")
            export = page.get_by_role("button", name="Download trace")
            expect(start).to_be_enabled()
            expect(export).to_be_disabled()
            start.click()
            expect(stop).to_be_enabled()
            page.evaluate("window.__sampleTrace()")
            page.get_by_role("tab", name="Live test").click()
            page.get_by_role("tab", name="Diagnostics").click()
            expect(stop).to_be_enabled()
            stop.click()
            expect(export).to_be_enabled()
            with page.expect_download() as downloaded:
                export.click()
            download = downloaded.value
            assert download.suggested_filename.endswith(".json")
            path = Path(output) / "trace.json"
            download.save_as(path)
            capture = json.loads(path.read_text(encoding="utf-8"))
            assert capture["capture_version"] == 1
            assert capture["enabled"] is False
            assert capture["rows"] == [
                {
                    "seq": 1,
                    "t": 0,
                    "kind": "rotate",
                    "binding": "1:channel:1",
                    "notches": 1,
                    "direction": "up",
                }
            ]
            requests = page.evaluate("window.__calls")
            assert any(r.get("timed") and r.get("enabled") for r in requests)
            assert any(r.get("anonymize") for r in requests)
        finally:
            browser.close()
    print("Chromium trace download passed")


if __name__ == "__main__":
    main()
