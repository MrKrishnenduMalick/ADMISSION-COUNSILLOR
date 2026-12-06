# Tara: AI admission counsellor for Adamas University

Tara helps students and parents choose a programme at Adamas University (Kolkata) and reach a concrete next step, by text or by voice, in
English, Hindi or Hinglish. She checks eligibility against the published rules, works out 2027-28 fees and scholarships from the official
schedule and policy, reasons through multi-constraint and what-if questions, counsels parents about hostel life using verified facts only,
and records a request for the admission team when someone needs a person.

```
                     Vapi (your account): model, voice, speech-to-text, prompt, calls — ONE assistant
caller / browser ─▶  └─ tool calls (x-vapi-secret) ─────────────┐
browser text chat ─────────────────────────────────────▶ FastAPI (Render): decision engine + tools ─▶ Supabase (Postgres)
staff ─▶ dashboard: requests, conversations, tool logs ─▶      │
admin ─▶ dashboard › Vapi: connect / create / sync / replace ──┴─▶ Vapi REST API (encrypted private key)
```

- **Vapi is the AI control centre.** The model, provider, voice, transcription, prompt and calls are configured in Vapi. FastAPI never calls
  an AI model, and there is **no OpenAI, Anthropic, Gemini or other AI key** anywhere in the project.
- **Vapi Integration Manager.** Sign in as admin, open **Vapi**, paste the account's private and public keys, then **Create new Tara
  assistant** or **Connect existing assistant**. Tara creates its 30 tools in that account, attaches them, and tests the backend. **Sync
  Vapi** is idempotent; **Replace Vapi account** switches to another account (one active account only) without deleting anything in Vapi or
  in Supabase. → [docs/VAPI_INTEGRATION_MANAGER.md](docs/VAPI_INTEGRATION_MANAGER.md)
- **Deterministic decisions.** Eligibility, fees, scholarships, comparisons, budget fit and what-ifs come from rules and official data, so
  the voice model can't invent them.
- **Languages.** English, Devanagari Hindi, romanised Hindi and Hinglish are understood; safety, assistance, hostel and what-if replies are
  written in the user's language. Bengali is postponed.
- **Hostel and parents.** Verified facts only; what the university doesn't publish (fees, CCTV, curfew, visiting rules …) is named as
  unpublished, with a consent-based call back.
- **Wellbeing, within limits.** Evidence-graded psychology answers, support under pressure, crisis safety first (112, Tele-MANAS 14416) in
  all three languages; private disclosures are never stored. → [docs/PSYCHOLOGICAL_SAFETY.md](docs/PSYCHOLOGICAL_SAFETY.md)
- **No call transfer, no second assistant.** Requests carry a reference (`TARA-…`) and a stage (Recorded → Notification pending/delivered →
  Staff assigned → Callback scheduled → Resolved/Closed); Tara never claims a step that didn't happen.

## Repository

| Path | What it is |
|---|---|
| `backend/app/engine/` | Decision engine. New in this upgrade: `language` (EN/HI/Hinglish), `hostel` (parent and hostel counselling), `mentor` (multi-constraint plans, what-if). Existing: `parsing`, `intents`, `eligibility`, `finance`, `recommend`, `goals`, `questions`, `facts`, `journey`, `pathways`, `assistance`, `escalation`, `wellbeing`, `decision`, `counsellor`, `memory` |
| `backend/app/integrations/` | Vapi Integration Manager: `tool_registry`, `vapi_api`, `vapi_manager`, `vapi_defaults`, `crypto` |
| `backend/app/knowledge/` | Official 2027-28 fee CSV, catalogue, knowledge base, sources, psychology knowledge, verified hostel facts |
| `backend/app/tools/registry.py` | 32 backend tools; 30 exposed to Vapi |
| `backend/app/routers/` | `chat`, `vapi` (tool calls and events), `dashboard`, `integrations` (admin Vapi API) |
| `backend/app/scenarios/` | Scenario generators, oracle, runner, mentor evaluation |
| `backend/sql/` | Migrations 001–007 (006: Vapi connection; 007: request stages) |
| `backend/tests/` | 552 tests, including a fake Vapi API (`fake_vapi.py`) |
| `frontend/` | Next.js 15 + Tailwind 4: `/` (talk to Tara), `/knowledge`; staff: `/dashboard`, `/requests`, `/conversations`, `/tool-logs`; admin: `/integrations` (Vapi). `e2e/` has three browser suites |
| `vapi/` | Reference `assistant.json` / `tools.json` generated from the registry (no secrets) |
| `docs/` | See below |

## Quick start (local, no accounts needed)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                     # set DASHBOARD_PASSWORD, ADMIN_PASSWORD and SESSION_SECRET
uvicorn app.main:app --reload --port 8000                # http://localhost:8000/health

cd ../frontend
npm ci
cp .env.example .env.local                               # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev                                              # http://localhost:3000
```

Locally, without Supabase the backend keeps data in memory and says so; without a Vapi connection the voice button is hidden and typing
reaches the same counsellor. In production (`APP_ENV=production`) the backend refuses to run on memory.

## Documentation

| Document | Contents |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, who decides what, a voice turn, data, reliability |
| [VAPI_INTEGRATION_MANAGER.md](docs/VAPI_INTEGRATION_MANAGER.md) | Connecting an account, Create Assistant, Connect Existing, Sync, Test, Replace, Disconnect, security, troubleshooting |
| [TOOL_REGISTRY.md](docs/TOOL_REGISTRY.md) | The 30 tools (generated from the code) |
| [SETUP_AND_DEPLOYMENT.md](docs/SETUP_AND_DEPLOYMENT.md) | Local setup, Supabase migrations, Render, Vercel, environment variables, live checks |
| [TESTING.md](docs/TESTING.md) | Every suite run, results, what is blocked and why |
| [MENTOR_EVALUATION.md](docs/MENTOR_EVALUATION.md) | 50 mentor questions in English and Hindi, scoring, results |
| [SCENARIO_COVERAGE_REPORT.md](docs/SCENARIO_COVERAGE_REPORT.md) | Scenario library: baseline vs added, deduplication, per-category results |
| [PSYCHOLOGICAL_SAFETY.md](docs/PSYCHOLOGICAL_SAFETY.md) · [WELLBEING.md](docs/WELLBEING.md) | Safety rules, Hindi crisis handling, privacy, Vapi retention; the wellbeing module |
| [IMPLEMENTATION_AUDIT.md](docs/IMPLEMENTATION_AUDIT.md) | What existed, what was improved, what was added, bugs fixed |
| [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | Including what could not be tested live |
| [EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) · [E2E_JOURNEYS.md](docs/E2E_JOURNEYS.md) · [AUDIT_FIXES.md](docs/AUDIT_FIXES.md) | Earlier hand-written evaluation, journey transcripts and audit (still passing) |

## Testing at a glance

552 backend tests pass; the scenario library has 2,096 unique scenarios (baseline 2,040) and 3,771 variants, all passing on text and
voice; the mentor evaluation passes 194/194 runs; three browser suites pass (35 + 32 + 17 checks). **No live Vapi or Supabase account was
available**, so those integrations were tested against a fake Vapi API and local Postgres 16 and are reported as blocked, not as passed.
