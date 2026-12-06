# Architecture

**Vapi → FastAPI → Supabase.** Vapi runs the conversational AI and voice. FastAPI runs every business rule deterministically. Supabase stores
the data. The Next.js frontend talks to both.

```
                         ┌───────────────────────────── Vapi (your account) ─────────────────────────────┐
 caller / browser voice ─▶  ONE assistant: model + provider, voice, speech-to-text, system prompt, calls   │
                         └───────────────┬───────────────────────────────────────────────┬───────────────┘
                                         │ tool calls (x-vapi-secret)                     │ call events
                                         ▼                                                ▼
 browser text chat ──▶ FastAPI (Render) ─ /api/sessions/*      /api/vapi/tools      /api/vapi/events
 staff dashboard  ──▶                   ─ /api/dashboard/*  ─▶ decision engine ─▶ tools ─▶ Supabase (Postgres)
 admin (Vapi page) ─▶                   ─ /api/admin/integrations/vapi/* ─▶ Vapi REST API (encrypted private key)
```

## Who decides what

| Concern | Where it lives |
|---|---|
| Conversational model, provider, temperature | Vapi assistant (changed in Vapi) |
| Voice, speech generation | Vapi assistant |
| Speech-to-text (Deepgram `nova-3`, `multi` for English/Hindi) | Vapi assistant |
| System prompt, personality | Vapi assistant (Tara's default prompt in `backend/app/prompts.py` is used only when Tara creates the assistant) |
| Which tools the assistant has | Synced by the Integration Manager from the backend registry |
| Eligibility, fees, scholarships, recommendations, comparisons, what-ifs | FastAPI decision engine (deterministic) |
| Language detection and Hindi/Hinglish understanding | FastAPI (`engine/language.py`), no translation service |
| Wellbeing, crisis safety, privacy | FastAPI (`engine/wellbeing.py`) |
| Hostel and parent counselling | FastAPI (`engine/hostel.py`, verified facts in `knowledge/hostel.py`) |
| Human-assistance requests | FastAPI + Supabase; no call transfer, no second assistant |
| Data | Supabase |

FastAPI **never calls an AI model**. There is no OpenAI, Anthropic, Gemini or other AI key anywhere in the project. In typed chat, the
backend's own replies are shown directly. In voice, Vapi's model speaks the tool results; the prompt and every tool result tell it to keep
numbers, fees, phone numbers and references exactly as given, and which language to answer in.

## A voice turn

1. The caller speaks; Vapi transcribes (Deepgram, multilingual).
2. Vapi's model calls `counsel_student` (or a lookup tool) → `POST /api/vapi/tools` with `x-vapi-secret`.
3. FastAPI checks the secret (environment secret or the active connection's), finds the session for the call, detects the language,
   runs the decision engine and the relevant tools, logs the tool calls, persists the conversation.
4. It returns a structured result: `say` (≤120 words, safety lines first), `next_question`, eligibility and fee facts,
   `language` + `reply_language` instruction, wellbeing state, assistance stage.
5. Vapi's model speaks it in the caller's language.

## The decision engine (`backend/app/engine/`)

`counsellor.compose` orchestrates one turn, in this order:

0. Safety: crisis and safety follow-ups (wellbeing) always first; "forget what I told you".
1. Answers to Tara's own pending offers (call back about unpublished hostel details; adopt a what-if as the real result).
2. An active human-assistance collection (name → phone → time → confirm).
3. **What-if / counterfactual** questions → `mentor.whatif` (works on a copy of the profile; the record is never overwritten).
4. Intent routing, including hostel/parent questions (→ `hostel.respond`) and psychology questions.
5. **Multi-constraint mentor questions** (marks + budget + goal …) → `mentor.plan`.
6. The existing handlers (eligibility, fees, scholarships, comparisons, recommendations, careers, roadmap …), at most three per turn.

Other modules: `parsing` (facts from text; now on Hindi-aware `language.canonical` text), `intents`, `eligibility`, `finance`, `recommend`,
`goals`, `questions`, `facts` (provenance and corrections), `journey`, `pathways`, `assistance`, `escalation`, `decision` (structured
result, voice text), `memory` (session).

## Language

`engine/language.py`: `detect()` labels each message `en`, `hi` (Devanagari) or `hinglish` (romanised Hindi or a mix). `canonical()`
converts Devanagari digits, rewrites units in place ("78 प्रतिशत" → "78 %", "6 लाख तक" → "up to 6 lakh") and appends English glosses for
known Hindi/Hinglish words, so the existing English rules match. Safety messages, the assistance flow, hostel counselling, greetings and
what-if results have hand-written Hindi and Hinglish versions; other text-chat details stay in English with a one-time note. Bengali is
not supported yet.

## Vapi integration (`backend/app/integrations/`)

| File | Role |
|---|---|
| `tool_registry.py` | Tool definitions (name, Vapi name, description, schema, endpoint, method, required, auth, version, active) built from the real handlers; ownership marker; conflict-prefix mapping |
| `vapi_api.py` | Small REST client: timeouts, readable errors, never echoes the key |
| `vapi_manager.py` | Single active connection: connect, create assistant, connect existing, sync, test, disconnect, replace; step reports; audit |
| `vapi_defaults.py` | Defaults for a **new** assistant only |
| `crypto.py` | Fernet encryption of stored credentials |

See VAPI_INTEGRATION_MANAGER.md and TOOL_REGISTRY.md.

## Data (Supabase, `backend/sql/`)

| Migration | Adds |
|---|---|
| 001, 002 | Original schema and seed |
| 003 | Assistance requests, events, notes, contact suppressions, decision traces, RLS |
| 004 | 2027-28 knowledge seed |
| 005 | `wellbeing_events` (content-free, restricted) |
| 006 | `vapi_integration` (one row, `id = 'active'`), `vapi_integration_audit` |
| 007 | `notification_status = 'pending'`; request stages |

All migrations are additive and idempotent (applied twice to Postgres 16 in testing). The backend uses the service-role key server-side
only; RLS is on with no public policies.

**Production never runs on memory silently.** With `APP_ENV=production` and no Supabase, writes are refused (HTTP 503) and `/health`
returns 503. If Supabase is configured but a write fails, nothing is kept in memory, the error is counted and shown on `/health`, and an
assistance request tells the student it could not be saved. Development keeps the in-memory fallback and says so on the dashboard.

## Human assistance

Consent → name, phone, time → confirm → a request with a reference (`TARA-YYMMDD-XXXXX`) in Supabase. Stage shown to staff is derived only
from what happened: Recorded → Notification pending / delivered → Staff assigned → Callback scheduled → Resolved / Closed. A team alert is
sent only if `TEAM_NOTIFY_WEBHOOK_URL` is set and counts as delivered only on a 2xx; staff can retry. Tara never says the team was told,
assigned or will call at a time unless that is recorded. No call transfer, no conferencing, no second assistant.

## Reliability

- `/live` (process up) and `/health` (readiness; 503 in production when config is invalid or the database is missing or unreachable).
- Timeouts: Vapi API 20 s (connect 10 s); Supabase calls 6 s; team webhook 5 s; backend self-test 45 s (covers a Render cold start).
- Per-IP rate limits on public endpoints (new conversations 20 / 10 min, messages 40 / min); staff sign-in 8 / 15 min. Vapi webhooks are
  authenticated by secret instead.
- Request IDs on every response, errors logged without personal data, CORS limited to configured origins.
- Vapi tool results are kept under Vapi's size budget without ever breaking the JSON.
