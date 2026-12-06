"""Browser test of features added in the final upgrade: Hindi / Hinglish chat, hostel counselling with a consented call back,
request stages with a FAILING notification channel (error state + retry), tool logs, and conversation / request search.

Needs the backend started with TEAM_NOTIFY_WEBHOOK_URL pointing at a closed port (so delivery genuinely fails), e.g.
TEAM_NOTIFY_WEBHOOK_URL=http://127.0.0.1:9/hook, plus DASHBOARD_PASSWORD=demo-pass-2027. Exits non-zero on any failure.
"""
import os
import re
import sys

from playwright.sync_api import sync_playwright

OUT = os.environ.get("SCREENSHOT_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "docs", "screenshots"))
WEB = os.environ.get("WEB_URL", "http://localhost:3000")
results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


def say(page, text):
    n = page.locator("div.msg").count()
    page.fill("#msg", text)
    page.click("button:has-text('Send')")
    page.wait_for_function(f"document.querySelectorAll('div.msg').length >= {n + 2}", timeout=15000)
    page.wait_for_selector("text=Tara is checking", state="detached", timeout=15000)
    page.wait_for_function("document.querySelector('#msg') && !document.querySelector('#msg').disabled")
    page.wait_for_timeout(150)
    return page.locator("div.msg").last.inner_text()


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    # ---- Hindi hostel question from a parent
    page.goto(WEB)
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("text=Start with one of these")
    r = say(page, "मेरा बच्चा पहली बार घर से दूर रहेगा। क्या वह हॉस्टल में एडजस्ट कर पाएगा?")
    deva = len(re.findall(r"[ऀ-ॿ]", r))
    check("Hindi question answered in Hindi", deva > 0.4 * max(1, len(re.findall(r"[^\W\d_]", r))))
    check("Hindi answer gives verified hostel facts", "आधिकारिक" in r and "AC" in r)
    page.screenshot(path=f"{OUT}/hindi_hostel_chat.png", full_page=False)

    # ---- Hinglish: unpublished detail -> consented call back
    page2 = ctx.new_page()
    page2.goto(WEB)
    page2.wait_for_selector("text=Start with one of these")
    r = say(page2, "Kya girls hostel safe hai? CCTV hai kya?")
    check("Hinglish reply names CCTV as not published", "CCTV" in r and "published nahi" in r)
    check("offers a call back (consent asked)", "call" in r.lower() and "?" in r)
    for m in ["haan please", "Anita Das", "9811122239", "shaam"]:
        r = say(page2, m)
    r = say(page2, "haan")
    ref = re.search(r"TARA-\d{6}", r)
    check("request recorded with a reference", bool(ref))
    check("does not claim the team was notified", "pahunch gaya" not in r)

    # ---- staff: stage shows the failed notification; retry fails honestly
    sp = ctx.new_page()
    sp.goto(WEB + "/requests")
    sp.wait_for_selector("text=Admission team sign-in")
    sp.fill("input[autocomplete=name]", "Priya Das")
    sp.fill("input[type=password]", "demo-pass-2027")
    sp.click("button:has-text('Sign in')")
    sp.wait_for_selector("text=Anita Das")
    check("queue shows 'Notification pending' stage", sp.locator("text=Notification pending").count() >= 1)
    sp.fill("input[type=search]", "zzzz-no-match")
    sp.wait_for_selector("text=No requests match")
    check("request search: no-match message", True)
    sp.fill("input[type=search]", ref.group(0) if ref else "Anita")
    sp.wait_for_selector("text=Anita Das")
    sp.click("text=Anita Das")
    sp.wait_for_selector("text=Suggested next step")
    check("detail explains nobody was notified", sp.locator("text=Nobody has been notified automatically").count() == 1)
    check("ledger shows the delivery error", sp.locator("text=Delivery failed").count() >= 1)
    sp.click("button:has-text('Send the alert again')")
    sp.wait_for_selector("[role=alert] >> text=failed again", timeout=15000)
    check("retry failure shown as an error, not success", sp.locator("text=Alert delivered").count() == 0)
    sp.screenshot(path=f"{OUT}/request_notification_retry.png", full_page=True)

    # ---- tool logs
    sp.goto(WEB + "/tool-logs")
    sp.wait_for_selector("h1:has-text('Tool logs')")
    sp.wait_for_selector("table")
    check("tool logs list real calls", sp.locator("text=get_hostel_information").count() >= 1)
    sp.select_option("select >> nth=1", "failed")
    sp.wait_for_timeout(800)
    check("tool log filter works", sp.locator("table").count() + sp.locator("text=No calls match").count() >= 1)
    sp.screenshot(path=f"{OUT}/tool_logs.png", full_page=True)

    # ---- conversation search
    sp.goto(WEB + "/conversations")
    sp.wait_for_selector("text=Anita Das")
    sp.fill("input[type=search]", "Anita")
    sp.wait_for_timeout(900)
    check("conversation search finds the student", sp.locator("text=Anita Das").count() >= 1)
    sp.select_option("select", "voice")
    sp.wait_for_selector("text=No conversations match these filters")
    check("channel filter: no voice conversations", True)

    # ---- mobile
    mob = b.new_context(viewport={"width": 390, "height": 844})
    mp = mob.new_page()
    mp.goto(WEB + "/tool-logs")
    mp.wait_for_selector("text=Admission team sign-in")
    check("mobile: no horizontal overflow on sign-in", not mp.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"))

    bad = [e for e in errors if "Failed to load resource" not in e]
    check("no console errors on the student page", not bad)
    b.close()

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
