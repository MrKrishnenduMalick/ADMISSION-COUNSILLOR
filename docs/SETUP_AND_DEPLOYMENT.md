# Setup and deployment

The architecture is unchanged: **Vapi → FastAPI (Render) → Supabase**, with the Next.js frontend on Vercel. No new service or LLM subscription is needed.

## 1. Local development

Requirements: Python 3.12, Node 20+.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env
```

Edit `backend/.env`. For local work, these two are enough:

```
DASHBOARD_PASSWORD=<choose one>
SESSION_SECRET=<python -c "import secrets;print(secrets.token_urlsafe(48))">
```

```bash
uvicorn app.main:app --reload --port 8000
curl http://localhost:8000/health         # "status": "ok" or "degraded" plus the missing settings (names only)
```

Frontend:

```bash
cd frontend
npm ci
cp .env.example .env.local                # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev                               # http://localhost:3000
```

- **Students:** use `/` (Talk to Tara) and `/knowledge`.
- **Staff:** sign in on `/dashboard` with your name and `DASHBOARD_PASSWORD`. The session lasts 12 hours and is stored in that browser tab only.
- **Admin:** sign in with `ADMIN_PASSWORD` to also manage the Vapi connection (Dashboard › Vapi). Without `ADMIN_PASSWORD`, development lets
  any signed-in user manage Vapi; production does not.

Without `SUPABASE_URL`, the backend uses an in-memory store **in development only**. Data is lost on restart, and both `/health` and the
dashboard say so. With `APP_ENV=production` and no Supabase, the backend refuses writes (HTTP 503) and `/health` returns 503.

## 2. Database (Supabase)

### New project

1. Create a Supabase project.
2. In **SQL Editor**, run the files in `backend/sql/` in order: `001_schema.sql`, `002_seed.sql`, `003_tara_v2.sql`, `004_seed_2027.sql`,
   `005_wellbeing.sql`, `006_vapi_integration.sql`, `007_request_stages.sql`.
3. From **Project Settings → API**, copy the **Project URL** and the **service_role** key. They go on Render only, never in the frontend.

### Existing Tara database (upgrade)

Run whichever of these you haven't run yet, in order: `003_tara_v2.sql`, `004_seed_2027.sql`, `005_wellbeing.sql`, `006_vapi_integration.sql`,
`007_request_stages.sql`. All are additive and idempotent: nothing is dropped, and running them twice is safe. That was tested by applying
001 → 007 and then all of them a second time on Postgres 16. What they do:
- `003` adds the human-assistance tables (`assistance_requests`, `assistance_request_events`, `assistance_request_notes`, `contact_suppressions`),
  `decision_traces`, the source registry tables, session-persistence columns on `conversations`, and consent and phone-hash columns on `leads`.
  It enables Row Level Security on every new table. `transfer_events` is kept, but marked deprecated.
- `004` loads the 2027-28 fees, sources, known conflicts and knowledge. It removes superseded 2026 and third-party knowledge rows.
- `005` adds `wellbeing_events`, a restricted, content-free audit of wellbeing conversations (category and risk only, never text), with RLS on.
- `006` adds `vapi_integration` (the single active Vapi connection; a check constraint allows only the row `id = 'active'`; keys stored
  encrypted) and `vapi_integration_audit` (who connected, synced, replaced or disconnected; no secrets). RLS on, no policies.
- `007` allows `notification_status = 'pending'` (set while a team alert is being sent) and makes sure the notification error and
  attempt-time columns exist. Request stages are derived in the API, not stored.

### Access control

Personal-data tables have RLS on and **no** policies, so only the service-role key (used by FastAPI) can read or write them.
The database also allows at most one open request per phone number, and every request must have recorded consent.

### Regenerating the seed

After changing `knowledge/data/national_fees_2027.csv`, `catalog.py`, `kb.py` or `sources.py`:

```bash
python scripts/generate_seed_sql.py
```

This rewrites `004_seed_2027.sql`. To check that what the application writes fits the schema, run this against a local Postgres:

```bash
DATABASE_URL=postgresql://postgres@localhost:5432/tara python scripts/check_schema_compat.py
```

It needs `pip install "psycopg[binary]"`. It inserts the rows produced by real conversations, then rolls back.

## 3. Backend on Render

`render.yaml` is a Render Blueprint (root `backend/`, start `uvicorn app.main:app`, health check `/health`). Set these environment variables:

| Variable | Value |
|---|---|
| `APP_ENV` | `production` (fails closed: no in-memory storage, Vapi webhooks refused without a secret) |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | from Supabase |
| `DASHBOARD_PASSWORD` | the staff password |
| `ADMIN_PASSWORD` | the admin password (must differ from the staff one); needed to manage Vapi from the dashboard |
| `SESSION_SECRET` | 32+ random characters (Render can generate it). Changing it signs everyone out and changes phone hashes |
| `INTEGRATION_ENCRYPTION_KEY` | recommended: a Fernet key that encrypts the stored Vapi private key (`python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`). If unset, a key derived from `SESSION_SECRET` is used |
| `PUBLIC_API_URL` | optional on Render (`RENDER_EXTERNAL_URL` is used); the public backend URL suggested to Vapi |
| `TEAM_NOTIFY_WEBHOOK_URL` | optional: Slack/Teams incoming webhook or an email relay. Receives the reference, reason and priority, never the phone number. Only an HTTP 2xx counts as "delivered"; staff can retry failures |
| `CORS_ORIGINS` | `https://<your-app>.vercel.app` (comma-separated list) |
| `CORS_ORIGIN_REGEX` | optional, for Vercel preview URLs, for example `^https://tara-[a-z0-9-]+\.vercel\.app$` |
| `VAPI_PUBLIC_KEY`, `VAPI_ASSISTANT_ID`, `VAPI_WEBHOOK_SECRET` | optional: only for the environment-only setup with `setup_vapi.py`. The dashboard connection replaces them |

No AI-provider key (OpenAI, Anthropic, Gemini …) is needed or read anywhere.

**Renamed variables:** `VAPI_PRIMARY_ASSISTANT_ID` became `VAPI_ASSISTANT_ID`, and `DASHBOARD_TOKEN` became `DASHBOARD_PASSWORD`. The old names are still
read, so an existing deployment keeps working, but `/health` warns until they are renamed. `VAPI_SQUAD_ID` is no longer used.

**Health checks.** Render's health check is `/health`. In production it returns 503 when configuration is invalid or Supabase is missing or
unreachable, so a broken deploy fails instead of quietly running on memory. `/live` only says the process is up.

After deploying, open `https://<render-app>/health`. `config_errors` must be empty. `config_warnings` lists optional settings that are missing.

## 4. Frontend on Vercel

- Root directory: `frontend`. Framework: Next.js.
- Environment variable: `NEXT_PUBLIC_API_URL=https://<render-app>.onrender.com` (no trailing slash). It is read at build time, so redeploy after changing it.
- Add the Vercel URL to `CORS_ORIGINS` on Render.

## 5. Vapi (voice)

**Normal route: the dashboard.** Sign in with `ADMIN_PASSWORD`, open **Vapi**, paste your Vapi private and public keys, then either
**Create new Tara assistant** or **Connect existing assistant** (Assistant ID). Tara creates and attaches its 30 tools and tests the backend.
Use **Sync Vapi** after each backend redeploy that changes tools, and **Replace Vapi account** to move to another account. Full guide:
[VAPI_INTEGRATION_MANAGER.md](VAPI_INTEGRATION_MANAGER.md). Nothing has to be copied into Render afterwards: the voice button reads the
active connection.

### Environment-only route (automation)

`backend/scripts/setup_vapi.py` uses the same tool definitions and assistant defaults:

```bash
export VAPI_PRIVATE_KEY=...            # PowerShell: $env:VAPI_PRIVATE_KEY="..."
export VAPI_WEBHOOK_SECRET=...         # the same value as on Render
export VAPI_ASSISTANT_ID=...           # optional: update this exact assistant instead of finding it by name

python scripts/setup_vapi.py --server-url https://<render-app>.onrender.com --dry-run   # writes vapi/*.json only
python scripts/setup_vapi.py --server-url https://<render-app>.onrender.com --diff      # what would change in your org
python scripts/setup_vapi.py --server-url https://<render-app>.onrender.com             # create/update tools + Tara
python scripts/setup_vapi.py --server-url https://<render-app>.onrender.com --verify    # check the live assistant
```

Then set `VAPI_PUBLIC_KEY`, `VAPI_ASSISTANT_ID` and `VAPI_WEBHOOK_SECRET` on Render. If a dashboard connection exists, it takes precedence.
Defaults for a new assistant (Vapi-hosted `gpt-4o-mini`, 11labs voice `Lw21wLjWqPPaL3TcYWek`, Deepgram `nova-3` with `multi`, audio
recording off) are in `backend/app/integrations/vapi_defaults.py`.

The script never deletes anything unless you ask: old transfer and handoff tools can be removed with `--prune-legacy`; old squads and
assistants are never touched.

### Checking a live call (needs your credentials; not done from this environment)

1. On the deployed site, click the microphone and say: "I got 74 percent in PCM. What's the fee for B.Tech CSE and what scholarship can I get?"
   Tara should say the 2027-28 figures (Rs 1,08,250 first semester, Rs 8,95,800 total) and the 10% merit band.
2. Say: "I'd like to talk to someone from the admission team." She should ask permission, then name, number and time, and read back a `TARA-…` reference.
   Repeat in Hindi ("मुझे admission team से बात करनी है") and Hinglish to check Deepgram's multilingual transcription and the reply language.
3. On `/requests`, the request should be pending, with the call's channel shown as voice.
4. On `/conversations`, that conversation's tool log should show `counsel_student` calls with `ok`.
5. In a separate call, say "I've been really stressed about exams." Tara should acknowledge it, explain one evidence-based technique and say how strong the
   evidence is, without asking you to share more. Then check your **Vapi organisation's call recording and transcript settings**. Vapi stores those on its
   own platform, outside Tara's privacy controls, so decide whether that is acceptable for conversations that may include wellbeing disclosures.
   Assistants created by Tara have audio recording off; see PSYCHOLOGICAL_SAFETY.md.
