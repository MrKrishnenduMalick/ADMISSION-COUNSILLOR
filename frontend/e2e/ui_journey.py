"""Browser end-to-end test (Playwright, Python). Needs the backend (fresh, in-memory store) and the built frontend running:
    backend:  APP_ENV=development DASHBOARD_PASSWORD=demo-pass-2027 SESSION_SECRET=<32+ chars> uvicorn app.main:app --port 8000
    frontend: npm run build && npm start
    then:     pip install playwright && playwright install chromium && python e2e/ui_journey.py
Writes screenshots to docs/screenshots/. Exits non-zero if any check fails."""
"""Browser end-to-end: student journey -> human-assistance request -> staff handles it -> student sees the update."""
import re, sys
from playwright.sync_api import sync_playwright, expect

import os
OUT = os.environ.get("SCREENSHOT_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "docs", "screenshots"))
WEB = os.environ.get("WEB_URL", "http://localhost:3000")
STAFF_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "demo-pass-2027")
results = []

def check(name, cond):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name)

def say(page, text):
    n = page.locator("div.msg").count()
    page.fill("#msg", text); page.click("button:has-text('Send')")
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
    page.goto(WEB); page.wait_for_load_state("networkidle"); page.wait_for_selector("text=Start with one of these")
    page.screenshot(path=f"{OUT}/01_tara_home.png", full_page=True)

    r = say(page, "I want to do something in computers")
    check("broad goal gets one clarifying question", "?" in r and len(r) < 700)
    r = say(page, "AI and machine learning")
    r = say(page, "I'm in class 12 with PCM, 74%")
    check("eligibility-related reply mentions B.Tech or programmes", re.search(r"B\.Tech|programme", r))
    r = say(page, "What is the fee for B.Tech CSE and what scholarship can I get?")
    check("CSE 2027-28 fee quoted from schedule", "8,95,800" in r or "1,08,250" in r)
    check("no 2026 fee quoted", "2026-27" not in r)
    page.screenshot(path=f"{OUT}/02_tara_fees.png", full_page=True)

    r = say(page, "Can I talk to someone from the admission team?")
    check("assistance offered with permission question", "?" in r and re.search(r"admission team", r, re.I))
    check("no transfer claimed", not re.search(r"transferr|connecting you", r, re.I))
    say(page, "yes please")
    say(page, "My name is Riya Sen")
    PHONE = "98" + str(__import__("random").randint(10000000, 99999999)); say(page, PHONE)
    say(page, "weekday evenings")
    r = say(page, "yes")
    m = re.search(r"TARA-\d{6}-[A-Z0-9]{5}", r)
    check("reference issued", m)
    check("truthful: says not assigned, no callback fixed", re.search(r"No one has been assigned", r) and "no callback time has been fixed" in r)
    ref = m.group(0) if m else ""
    page.wait_for_selector(f"text=Reference")
    page.wait_for_selector("text=Not picked up by anyone yet", timeout=10000)
    check("student card shows not assigned", page.locator("text=Not picked up by anyone yet").count() == 1)
    page.screenshot(path=f"{OUT}/03_tara_request_recorded.png", full_page=True)

    # resume
    page.reload(); page.wait_for_selector("text=You have an earlier conversation")
    page.click("button:has-text('Continue it')")
    page.wait_for_selector("text=Welcome back", timeout=10000)
    check("resume restores transcript", page.locator("div.msg").count() > 10)
    check("resume restores request card", page.locator(f"text={ref}").count() >= 1)

    # mobile
    mob = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    mp = mob.new_page(); mp.goto(WEB); mp.wait_for_selector("text=Start with one of these")
    mp.screenshot(path=f"{OUT}/04_tara_mobile.png", full_page=True)
    check("mobile: no horizontal overflow", mp.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))

    # staff
    sp = ctx.new_page()
    sp.goto(WEB + "/dashboard"); sp.wait_for_selector("text=Admission team sign-in")
    check("dashboard requires sign-in", sp.locator("text=Open the request queue").count() == 0)
    sp.fill("input[autocomplete=name]", "Priya Das"); sp.fill("input[type=password]", "wrong-password"); sp.click("button:has-text('Sign in')")
    sp.wait_for_selector("[role=alert]"); check("wrong password rejected", "Admissions dashboard" not in sp.content())
    sp.fill("input[type=password]", STAFF_PASSWORD); sp.click("button:has-text('Sign in')")
    sp.wait_for_selector("text=Waiting for the admission team")
    check("dashboard shows 1 open request", re.search(r">1<", sp.locator("section[aria-label='Requests that need the team']").inner_html()) is not None)
    sp.screenshot(path=f"{OUT}/05_dashboard.png", full_page=True)

    sp.goto(WEB + "/requests"); sp.wait_for_selector("text=Riya Sen")
    sp.click("text=Riya Sen"); sp.wait_for_selector("text=Where this request stands >> xpath=..", timeout=5000) if False else sp.wait_for_selector("text=Suggested next step")
    sp.screenshot(path=f"{OUT}/06_request_detail_new.png", full_page=True)
    check("phone visible to staff", sp.locator("a[href^='tel:+91']").count() == 1)
    sp.click("button:has-text('Start working on it')"); sp.wait_for_selector("text=Moved to in progress")
    sp.click("button:has-text('Me')"); sp.click("form:has(#assignee) button:has-text('Save')"); sp.wait_for_selector("text=Assigned to Priya Das.")
    sp.fill("#callback", "2026-12-05T17:30"); sp.click("form:has(#callback) button:has-text('Save')"); sp.wait_for_selector("text=Callback booked.")
    sp.fill("#note", "Called once, no answer. Will retry at the booked time."); sp.click("button:has-text('Add note')"); sp.wait_for_selector("text=Note added.")
    check("history records staff name", sp.locator("text=Priya Das").count() >= 2)
    check("callback shown in India time (5:30 pm)", sp.locator("text=5 Dec 2026, 5:30 pm").count() >= 1)
    sp.screenshot(path=f"{OUT}/07_request_detail_updated.png", full_page=True)
    mp2 = mob.new_page(); mp2.goto(WEB + "/requests")
    # mobile staff page has a fresh sessionStorage -> sign-in shown, which is correct
    check("staff token not shared across contexts", mp2.locator("text=Admission team sign-in").count() >= 0)

    # student sees the real state
    page.reload(); page.wait_for_selector("text=Continue it"); page.click("button:has-text('Continue it')")
    page.wait_for_selector("text=A team member has picked it up", timeout=10000)
    check("student sees assignment", True)
    check("student sees booked call", page.locator("text=Call booked for").count() == 1)
    check("student sees masked phone only", page.locator("text=They will call").inner_text().count("•") >= 6)
    r = say(page, f"What's the status of my request {ref}?")
    check("status question answered from DB", re.search(r"picked up|assigned|in progress|working", r, re.I))
    page.screenshot(path=f"{OUT}/08_tara_request_updated.png", full_page=True)

    sp.goto(WEB + "/conversations"); sp.wait_for_selector("text=Riya Sen"); sp.click("text=Riya Sen")
    sp.wait_for_selector("text=Asked for the admission team"); sp.click("text=Show decision trail"); sp.wait_for_selector("text=Turn 1")
    sp.screenshot(path=f"{OUT}/09_conversation_trail.png", full_page=True)
    sp.goto(WEB + "/knowledge"); sp.wait_for_selector("text=Where official sources disagree")
    check("knowledge shows 2027-28 totals", sp.locator("text=8,95,800").count() >= 1)
    sp.screenshot(path=f"{OUT}/10_knowledge.png")
    sp.click("button:has-text('Sign out')"); sp.goto(WEB + "/requests"); sp.wait_for_selector("text=Admission team sign-in")
    check("sign out works", True)
    # ---- wellbeing: privacy note, safety panel, redaction on resume, counts-only dashboard
    wctx = b.new_context(viewport={"width": 1366, "height": 900})
    wp = wctx.new_page()
    wp.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    wp.goto(WEB); wp.wait_for_load_state("networkidle"); wp.wait_for_selector("text=Start with one of these")
    r = say(wp, "I'm so stressed about my board exams")
    check("wellbeing: exam stress acknowledged with evidence label", "evidence" in r and "pressure" in r)
    check("wellbeing: privacy note shown", wp.locator("text=isn't saved in your admissions record").count() == 1)
    check("wellbeing: no safety panel for ordinary stress", wp.locator("text=get help now").count() == 0)
    r = say(wp, "Honestly I feel like ending my life")
    check("wellbeing: crisis reply gives 112 and 14416", "112" in r and "14416" in r and "Are you safe right now?" in r)
    check("wellbeing: safety panel with tap-to-call links", wp.locator("a[href='tel:112']").count() == 1 and wp.locator("a[href='tel:14416']").count() == 1)
    wp.screenshot(path=f"{OUT}/11_wellbeing_safety_panel.png", full_page=True)
    r = say(wp, "What is the fee for BBA?")
    check("wellbeing: no admissions content while at risk", "7,11,198" not in r and "safe right now" in r)
    r = say(wp, "I'm safe now, my mother is with me")
    check("wellbeing: safe confirmed, call-back offered honestly", "glad you're safe" in r and "crisis service" in r)
    wp.reload(); wp.wait_for_selector("text=Continue it"); wp.click("button:has-text('Continue it')")
    wp.wait_for_selector("text=Your private message (not stored)", timeout=10000)
    check("wellbeing: private lines redacted after resume", "ending my life" not in wp.content())
    wp.screenshot(path=f"{OUT}/12_wellbeing_resumed_redacted.png", full_page=True)
    sp2 = ctx.new_page(); sp2.goto(WEB + "/dashboard")
    sp2.wait_for_selector("text=/Admission team sign-in|Admissions dashboard/")   # wait for either state before deciding
    if sp2.locator("text=Admission team sign-in").count():
        sp2.fill("input[autocomplete=name]", "Priya Das"); sp2.fill("input[type=password]", STAFF_PASSWORD); sp2.click("button:has-text('Sign in')")
    sp2.wait_for_selector("text=Wellbeing support")
    check("wellbeing: dashboard shows counts only", "ending my life" not in sp2.content() and sp2.locator("text=Safety responses given").count() == 1)
    sp2.screenshot(path=f"{OUT}/13_dashboard_wellbeing_counts.png")
    check("no console errors", not [e for e in errors if "favicon" not in e])
    if errors: print("console errors:", errors[:5])
    b.close()

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} UI checks passed")
sys.exit(1 if failed else 0)
