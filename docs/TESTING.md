# Testing: what was run and what it showed

All results are from this delivery's final code, run in a Linux sandbox on 5–6 Dec 2026. Nothing is estimated. Anything that could not be
tested is listed under **Blocked** with the reason. No result for a live Vapi or Supabase account is claimed.

## How to run

```bash
cd backend
pip install -r requirements-dev.txt
pytest -q                                            # 552 tests
python scripts/build_scenario_library.py             # full library: text + voice + every variant + mutation check (~11 min)
python scripts/run_mentor_eval.py                    # 50 mentor questions, EN + HI, text + voice -> docs/MENTOR_EVALUATION.md
python scripts/run_evaluation.py                     # 131 hand-written scenarios -> docs/EVALUATION_REPORT.md
E2E_WRITE=1 pytest tests/test_e2e_journeys.py        # 12 journeys -> docs/E2E_JOURNEYS.md
DATABASE_URL=postgresql://... python scripts/check_schema_compat.py   # every row the app writes, against real Postgres (pip install "psycopg[binary]")

cd ../frontend
npm ci && npm run typecheck && npm run build
# browser tests (pip install playwright && playwright install chromium), with the backend and `npm start` running:
python e2e/ui_journey.py          # student + staff journey (DASHBOARD_PASSWORD=demo-pass-2027)
python e2e/vapi_manager.py        # Vapi Integration Manager against the fake Vapi (see the file header for the stack)
python e2e/dashboard_extras.py    # Hindi chat, hostel call back, request stages + retry, tool logs, search
```

## Results

| Suite | Result |
|---|---|
| Backend pytest | **552 passed, 0 failed** (baseline before this upgrade: 405) |
| Scenario library | **2,096 unique, 2,096 passing on text and voice; 3,771 / 3,771 parameter variants passing**; 0 invalid; mutation check 14 / 14 injected faults caught |
| Mentor evaluation | **194 / 194 runs passed** (50 questions × EN/HI × text/voice); factual 100%, reasoning 100%, safety 100%; language: 68% fully in the question's language, 32% English details with a note, 0 mismatches; held-out 10 / 10 (7 / 10 on first run) |
| Hand-written evaluation | 131 / 131 |
| End-to-end journeys | 12 / 12 |
| Migrations on PostgreSQL 16 | 001 → 007 applied, then all applied again: no errors |
| Schema compatibility | Every row from 13 conversations (incl. Hindi, hostel call back, mentor, what-if) and the Vapi connection + audit rows accepted by Postgres; no private wellbeing text (English or Hindi) and no Vapi key in any table |
| Frontend | `tsc --noEmit` clean; `next build` succeeds (8 routes) |
| Browser: student + staff journey | 35 / 35 |
| Browser: Vapi Integration Manager | 32 / 32 |
| Browser: dashboard additions | 17 / 17 |

## What the new backend tests cover

| File | Tests | Covers |
|---|---|---|
| `test_vapi_integration_manager.py` | 21 | Credential validation (wrong key → nothing saved; public-key format; keys swapped), encryption at rest, no key or secret in any response; **Workflow A** (assistant + 30 tools created, attached, events URL, recording off, backend reached, tool executes); **idempotent sync** (second run makes no writes); only changed Tara tools updated; retired tools detached, never deleted; **Workflow B** (every assistant setting preserved, only `toolIds` patched, name conflict → `tara_` tool, owner's tool untouched, events left alone unless opted in, recording warning); assistant from another account refused; switching assistant needs confirmation; **replacement A → B** (confirmation required, invalid new key keeps A, A's secret refused afterwards, nothing deleted in A, Supabase conversations intact, B set up, public config switches); disconnect; unreachable backend and Vapi 5xx reported as failures; Test connection detects detached tools; admin-only access and production fail-closed; registry completeness; unrelated tool names not executed |
| `test_language.py` | 39 | Detection (EN / HI / Hinglish, Bengali not mistaken for Hindi), the three example sentences understood as a parent's hostel-adjustment question, Hindi marks and Devanagari digits, Hindi/Hinglish intents, English text unaffected, Hindi crisis answered in Hindi, assistance flow in Hindi (Devanagari name and digits) and Hinglish, one-time English note (text only), language persistence; **voice channel separately**: `reply_language` instruction, transcript sets language for later lookups, Hindi crisis on voice; long tool results stay valid JSON |
| `test_hostel_parent.py` | 67 | 20 parent/hostel scenarios × English, Hindi, Hinglish (60 cases): hostel module answered, reply language, verified facts, unpublished topics named, no invented times/fees/CCTV/guards/visiting rules, facts and advice in separate paragraphs, a next step; consented call back in 3 languages (reason and summary checked in the stored request); declining records nothing; follow-up continues without repeating; risk in a hostel context still gets the safety response |
| `test_mentor.py` | 6 | Evaluation thresholds, held-out set, what-if never changes the record (and can be adopted on request), counterfactual subjects keep the real stream, "what if there's an emergency" is not a profile what-if, plans respect the budget |
| `test_reliability.py` | 9 | A real production-mode process without Supabase: `/health` 503, `/live` 200, writes 503; unavailable store refuses writes; failed Supabase writes not kept in memory in production; per-IP rate limit (429 after 20 new sessions, separate per IP); request stages reflect only what happened; failed notification → "Notification pending", retry fails honestly then succeeds, then 409; retry without a channel refused; Vapi timeout reported cleanly |

The 405 earlier tests (engine, API, security, wellbeing and privacy, scenarios, E2E journeys, CLI Vapi sync) still pass. Two older
expectations were changed on purpose, and the reason is recorded in the test: the Vapi webhook secret is no longer mandatory in the
environment (the dashboard connection supplies one) but the webhook is still refused in production when no secret exists anywhere; and
the scenario runner's crisis check now also accepts the same safety question asked in Hindi or Hinglish ("क्या आप अभी सुरक्षित हैं?",
"Kya aap abhi safe hain?"), since a Hinglish crisis message is now answered in Hinglish.

## How the mentor evaluation is scored

Not by keyword matching: every rupee amount must be reproducible from the official fee CSV and scholarship policy by the evaluator's own
arithmetic; budget sections are checked against the budget; what-ifs must leave the stored record unchanged; psychology answers must come
from the vetted knowledge base with an evidence label; hostel answers may not state unpublished facts. See MENTOR_EVALUATION.md.

## Blocked (no credentials available here)

| Check | Why blocked | What to do |
|---|---|---|
| Connect a real Vapi account; create / connect an assistant; sync tools; test | No Vapi keys in this environment | Follow VAPI_INTEGRATION_MANAGER.md; each step reports what Vapi answered |
| Real voice calls in English, Hindi, Hinglish | Needs Vapi + phone/browser audio | SETUP_AND_DEPLOYMENT.md §5, "Checking a live call" |
| Vapi recording / transcript retention | Needs a Vapi account | Check the assistant's artifact plan and your account's retention settings |
| Live Supabase project | No project credentials | Run migrations 001–007, deploy, open `/health` |
| Real team-notification webhook | No webhook | Set `TEAM_NOTIFY_WEBHOOK_URL`; create a test request; check the stage becomes "Notification delivered" |

## Not tested

- How Vapi's hosted model rephrases tool results aloud, including its Hindi.
- Speech recognition of Hindi / Hinglish audio (Deepgram `multi`).
- Load beyond a single process (rate limits are per process).
