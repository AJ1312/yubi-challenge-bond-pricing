"""Optional desktop and mobile acceptance test against a running desk."""

import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with TemporaryDirectory() as directory, sync_playwright() as p:
    base = Path(directory)
    b = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), headless=True)
    page = b.new_page(viewport={"width": 1400, "height": 960})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://localhost:3000")
    expect(page.locator("#clean")).to_have_text("102.6272")
    page.get_by_text("Rate shocks", exact=True).click()
    expect(page.locator("tbody tr")).to_have_count(7)
    page.get_by_text("Demand", exact=True).click()
    expect(page.locator("#detailContent")).to_contain_text("-2.326")
    page.get_by_text("Edit observations", exact=True).click()
    page.locator("textarea").fill("[]")
    page.get_by_text("Apply and reprice").click()
    expect(page.locator("#detailContent")).to_contain_text("At least three")
    page.locator("#bonds").select_option("2")
    expect(page.locator("#payments")).to_have_text("1")
    page.locator("#terms").click()
    before = json.loads(page.locator("textarea").input_value())
    page.locator("textarea").fill(json.dumps(dict(before, face="-1")))
    page.get_by_text("Apply and reprice").click()
    expect(page.locator(".error")).to_contain_text("face")
    page.locator("textarea").fill(json.dumps(dict(before, face="2000000")))
    page.get_by_text("Apply and reprice").click()
    expect(page.locator("#modal")).not_to_be_visible()
    page.locator("#marketEdit").click()
    market = json.loads(page.locator("textarea").input_value())
    market["curve"][3]["zero_pct"] = "8"
    page.locator("textarea").fill(json.dumps(market))
    page.get_by_text("Apply and reprice").click()
    expect(page.locator("#modal")).not_to_be_visible()
    page.locator("#replay").click()
    expect(page.locator("#proofStatus")).to_contain_text("Matched")
    with page.expect_download() as event:
        page.locator("#download").click()
    event.value.save_as(base / "receipt-test.json")
    page.locator("#file").set_input_files(base / "receipt-test.json")
    expect(page.locator("#notice")).to_contain_text("Replay matched")
    record = json.loads((base / "receipt-test.json").read_text())
    record["result"]["dirty"] = "12.0"
    page.locator("#file").set_input_files(
        {
            "name": "edited.json",
            "mimeType": "application/json",
            "buffer": json.dumps(record).encode(),
        }
    )
    expect(page.locator("#notice")).to_contain_text("Verification failed")
    page.set_viewport_size({"width": 375, "height": 812})
    page.reload()
    expect(page.locator("#clean")).to_have_text("102.6272")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#guide").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).not_to_be_visible()
    assert not errors, errors
    print("Desktop and 375px mobile workflows passed; no JavaScript errors.")
    b.close()
