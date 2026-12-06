"""Browser test of the Vapi Integration Manager against a FAKE Vapi API (backend/tests/fake_vapi.py). No real Vapi account.

Start the stack first:
    backend/  python -m tests.fake_vapi --port 8900
    backend/  APP_ENV=development DASHBOARD_PASSWORD=demo-pass-2027 ADMIN_PASSWORD=admin-pass-2027 VAPI_API_BASE=http://127.0.0.1:8900 \
              SESSION_SECRET=<32+ chars> uvicorn app.main:app --port 8000
    frontend/ npm run build && npm start
    then      python e2e/vapi_manager.py
Exits non-zero if any check fails. Screenshots go to docs/screenshots/vapi_*.png.
"""
import json
import os
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

OUT = os.environ.get("SCREENSHOT_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "docs", "screenshots"))
WEB = os.environ.get("WEB_URL", "http://localhost:3000")
API = os.environ.get("API_URL", "http://localhost:8000")
STAFF_PW, ADMIN_PW = "demo-pass-2027", "admin-pass-2027"
KEY_A, PUB_A = "priv-key-account-A-0001", "11111111-1111-4111-8111-111111111111"
KEY_B, PUB_B = "priv-key-account-B-0002", "22222222-2222-4222-8222-222222222222"
EXISTING_B = "0b0b0b0b-0000-4000-8000-00000000000b"
BACKEND = API
results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


def sign_in(page, name, pw):
    page.goto(f"{WEB}/integrations")
    page.wait_for_load_state("networkidle")
    if page.locator("button:has-text('Sign out')").count():
        page.click("button:has-text('Sign out')")
    page.fill("input[autocomplete=name]", name)
    page.fill("input[type=password]", pw)
    page.click("button:has-text('Sign in')")
    page.wait_for_load_state("networkidle")


def finish(page, label):
    panel = page.locator(f"section[aria-label='{label} progress']")
    panel.wait_for()
    page.wait_for_selector("text=Working with Vapi", state="detached", timeout=90000)
    return panel.inner_text()


def secrets_absent(page):
    html = page.content()
    return KEY_A not in html and KEY_B not in html


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "401" not in m.text and "400" not in m.text and "403" not in m.text and "409" not in m.text else None)

    sign_in(page, "Staff member", STAFF_PW)
    page.wait_for_selector("text=Administrators only", timeout=10000)
    check("staff role sees 'Administrators only'", page.locator("text=Connect your Vapi account").count() == 0)

    sign_in(page, "Registrar", ADMIN_PW)
    page.wait_for_selector("text=Connect your Vapi account")
    check("not connected state shown", page.locator("text=No Vapi account is connected").count() == 1)
    page.screenshot(path=f"{OUT}/vapi_01_not_connected.png", full_page=True)

    # --- wrong key: error, nothing saved
    page.fill("form[aria-label='Connect Vapi'] input[type=password]", "wrong-key-9999")
    page.fill("input[placeholder^='xxxxxxxx']", PUB_A)
    page.fill("input[type=url]", BACKEND)
    page.click("button:has-text('Connect Vapi')")
    txt = finish(page, "Connect Vapi")
    check("invalid key shows Vapi's rejection", re.search(r"rejected the private API key", txt) is not None)
    check("invalid key: still not connected", page.locator("text=No Vapi account is connected").count() == 1)
    check("invalid key: no success message", "Vapi connected" not in txt)
    page.screenshot(path=f"{OUT}/vapi_02_invalid_key.png", full_page=True)

    # --- connect A
    page.fill("form[aria-label='Connect Vapi'] input[type=password]", KEY_A)
    page.click("button:has-text('Connect Vapi')")
    txt = finish(page, "Connect Vapi")
    check("account A connected", "Vapi connected" in txt)
    check("key hint shown, key itself never shown", page.locator("text=…0001").count() >= 1 and secrets_absent(page))

    # --- workflow A: create assistant
    page.click("button:has-text('Create new Tara assistant')")
    txt = finish(page, "Create new Tara assistant")
    check("create: success message", "New Tara assistant created and connected" in txt)
    check("create: every step done, backend reached", "Backend receives tool calls" in txt and "Failed" not in page.locator("section[aria-label='Create new Tara assistant progress'] [aria-label=Failed]").all_inner_texts())
    check("create: 30 of 30 tools synced", page.locator("text=30 of 30 synced").count() == 1)
    check("create: assistant status ready", page.locator("section[aria-label='Connection status'] >> text=ready").count() >= 1)
    page.screenshot(path=f"{OUT}/vapi_03_created.png", full_page=True)

    page.click("button:has-text('Sync Vapi')")
    txt = finish(page, "Sync Vapi")
    check("sync again: nothing created or updated", "0 created, 0 updated, 30 already up to date" in txt)
    page.click("button:has-text('Test connection')")
    txt = finish(page, "Test connection")
    check("test connection passes", "Connection test passed" in txt)

    page.click("summary:has-text('Tool registry')")
    page.wait_for_selector("table >> text=get_fee_details")
    check("registry lists tools as synced", page.locator("table >> text=synced").count() >= 30)

    # --- replace A -> B
    page.click("button:has-text('Replace Vapi account')")
    dlg = page.locator("dialog[open]")
    dlg.wait_for()
    check("replace dialog explains nothing is deleted in Vapi", "nothing is deleted there" in dlg.inner_text())
    dlg.locator("input[type=password]").fill(KEY_B)
    dlg.locator("input[placeholder^='xxxxxxxx']").fill(PUB_B)
    check("replace disabled until confirmed", dlg.locator("button:has-text('Replace account')").is_disabled())
    dlg.locator("input[type=checkbox]").check()
    page.screenshot(path=f"{OUT}/vapi_04_replace_dialog.png", full_page=False)
    dlg.locator("button:has-text('Replace account')").click()
    txt = finish(page, "Replace Vapi account")
    check("replace: success", "Vapi account replaced" in txt)
    check("replace: new key hint, no assistant", page.locator("text=…0002").count() >= 1 and page.locator("text=Choose Tara's assistant").count() == 1)

    # --- workflow B: existing assistant in account B (has its own get_fee_details tool)
    page.fill("input[placeholder='From Vapi › Assistants']", EXISTING_B)
    page.click("button:has-text('Connect existing assistant')")
    txt = finish(page, "Connect existing assistant")
    check("existing: connected and tools attached", "Existing assistant connected" in txt)
    check("existing: settings not changed is stated", "will not be changed" in txt)
    check("existing: name clash handled with tara_ prefix", "tara_" in txt and page.locator("text=1 use a tara_ name").count() == 1)
    check("existing: call events left alone", page.locator("text=Not sent to Tara").count() == 1)
    page.click("summary:has-text('Tool registry')")
    page.wait_for_selector("table >> text=tara_get_fee_details")
    check("registry refreshes after switching account and shows the renamed tool", True)
    page.screenshot(path=f"{OUT}/vapi_05_existing.png", full_page=True)

    cfg = json.load(urllib.request.urlopen(f"{API}/api/public/config"))
    check("student page now uses account B's public key", cfg["voice"]["public_key"] == PUB_B and cfg["voice"]["assistant_id"] == EXISTING_B)
    check("no private key in public config", KEY_A not in json.dumps(cfg) and KEY_B not in json.dumps(cfg))

    # --- history + secrets
    check("history lists replacement", page.locator("section[aria-label='Connection history'] >> text=Replaced account").count() >= 1)
    check("no private key anywhere on the page", secrets_absent(page))

    # --- mobile layout
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    check("mobile: no horizontal overflow", not overflow)
    page.screenshot(path=f"{OUT}/vapi_06_mobile.png", full_page=True)
    page.set_viewport_size({"width": 1366, "height": 900})

    # --- disconnect
    page.click("button:has-text('Disconnect Vapi')")
    dlg = page.locator("dialog[open]")
    dlg.wait_for()
    dlg.locator("button:has-text('Disconnect')").click()
    finish(page, "Disconnect Vapi")
    page.wait_for_selector("text=No Vapi account is connected")
    check("disconnect: back to not connected", True)
    cfg = json.load(urllib.request.urlopen(f"{API}/api/public/config"))
    check("disconnect: voice hidden on the student page", cfg["voice"]["available"] is False)

    # --- tool logs page
    page.goto(f"{WEB}/tool-logs")
    page.wait_for_selector("h1:has-text('Tool logs')")
    page.wait_for_load_state("networkidle")
    check("tool logs page renders", page.locator("text=No tool calls yet").count() + page.locator("table").count() >= 1)
    page.screenshot(path=f"{OUT}/vapi_07_tool_logs.png", full_page=True)

    check("no unexpected console errors", not errors)
    if errors:
        print("\n".join(errors[:5]))
    b.close()

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
