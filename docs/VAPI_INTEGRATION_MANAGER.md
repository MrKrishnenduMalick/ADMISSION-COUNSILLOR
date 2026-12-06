# Vapi Integration Manager

Dashboard › **Vapi** (`/integrations`). This is where you connect the one Vapi account Tara uses, choose its assistant and keep Tara's
tools attached to it. You never create tools by hand in Vapi.

**Vapi is the AI control centre.** The model, model provider, voice, speech recognition, system prompt and calls all live in your Vapi
account and are changed there. Tara's backend holds no AI-provider key and never calls a model. This page only manages the connection:
credentials, which assistant, and the tools that let that assistant use Tara's backend.

```
You (admin) ─▶ Dashboard › Vapi ─▶ FastAPI /api/admin/integrations/vapi/* ─▶ Vapi REST API (your private key)
                                         │
Caller ─▶ Vapi assistant (your model, voice, prompt) ─▶ POST /api/vapi/tools  (x-vapi-secret) ─▶ decision engine ─▶ Supabase
```

## Before you start

1. On the backend (Render), set `ADMIN_PASSWORD` (different from `DASHBOARD_PASSWORD`) and preferably `INTEGRATION_ENCRYPTION_KEY`
   (see `backend/.env.example` for the one-line command that generates it). Redeploy.
2. Run the migrations up to `006_vapi_integration.sql` and `007_request_stages.sql` (see SETUP_AND_DEPLOYMENT.md).
3. Sign in to the dashboard with the **admin** password. Staff signed in with the team password see "Administrators only" on this page.
4. In Vapi: **Dashboard › API Keys**. You need the **private** key and the **public** key.

## The normal flow

1. **Connect Vapi.** Paste the private key, the public key, and the backend URL (prefilled from `PUBLIC_API_URL` or Render's
   `RENDER_EXTERNAL_URL`). Tara checks the private key with Vapi (it must be able to list assistants and tools) **before** saving
   anything. A wrong key is reported and nothing is stored.
2. **Choose the assistant:**
   - **Create new Tara assistant** (Option A), or
   - **Connect existing assistant** (Option B): paste the Assistant ID from Vapi › Assistants.
3. Both options **sync the tools automatically**, attach them, and finish with a live **backend test** (step "Backend receives tool calls").
4. Use **Sync Vapi** whenever the backend is redeployed with new or changed tools, and **Test connection** any time.

Every operation shows its steps as they happened (done, warning, skipped, failed). A success message appears only when every step succeeded.

## Option A: create a new Tara assistant

What happens, in order:

1. The key is re-checked against the connected account.
2. Tara's 30 tools are created in that account (or reused if Tara-managed copies already exist for this backend — no duplicates).
3. A new assistant **"Tara - Adamas Admission Counsellor"** is created with: Tara's system prompt, a Vapi-hosted model (`gpt-4o-mini`,
   billed by Vapi — no OpenAI key on your side), an ElevenLabs voice, Deepgram `nova-3` with `language: multi` (English, Hindi and
   code-switching), the 30 tools attached, call events sent to `<backend>/api/vapi/events`, and **call audio recording off**
   (see PSYCHOLOGICAL_SAFETY.md).
4. The new Assistant ID is saved as Tara's only active assistant and shown on the page.
5. Sync verifies, from Vapi's own view, that every tool is attached, points at `<backend>/api/vapi/tools` and has the registry's schema,
   then calls the backend exactly as Vapi would.

These are starting defaults. Afterwards, change the model, voice or prompt **in Vapi**; Sync never overwrites them.

## Option B: connect an existing assistant

1. Tara fetches the Assistant ID **with the connected account's key**. If it doesn't exist in that account, you get
   "No assistant with this ID exists in the connected Vapi account" and nothing changes.
2. Tara reports what it found (model, voice, number of tools) and states that these settings will not be changed.
3. Missing Tara tools are created; existing Tara-managed ones are reused.
4. Tara updates **only the assistant's tool list** (`model.toolIds`): your current tools stay, Tara's are added. The rest of the
   assistant — model, provider, temperature, prompt, voice, transcriber, first message, server URL, other tools — is sent back exactly as
   Vapi returned it. (Tested: the fake-Vapi test compares every field before and after.)
5. **Call events** (transcripts, end-of-call reports to Tara) are **off by default** for an existing assistant, because they require
   changing its server URL and another system may be using it. Tools work either way. Tick "Also send call transcripts…" to opt in.
6. If the assistant already has an unrelated tool with the same name as a Tara tool (say your own `get_fee_details`), Tara does **not**
   touch it: Tara's tool is created as `tara_get_fee_details`, the conflict is listed in the report, and the backend accepts that name.
7. If the assistant has call-transfer tools, Sync warns (Tara doesn't transfer calls) but leaves them alone.
8. If the assistant records call audio, Sync warns and leaves it alone.

## Sync Vapi

Safe to press any number of times. Each run:

1. Validates the key and fetches the assistant.
2. Lists the account's tools and finds Tara-managed ones (description marker **and** this backend's URL).
3. Compares them with the registry (`docs/TOOL_REGISTRY.md`): creates missing ones, updates a Tara-managed tool only if its version,
   URL or secret changed, and leaves everything else alone. A second Sync with nothing changed makes **no** write calls to Vapi.
4. Attaches the tools (union with what's there). A Tara-managed tool that was retired from the registry is **detached, never deleted**.
5. Verifies in Vapi: attached, correct URL, correct schema.
6. Runs the backend test.
7. Saves a report: created / updated / unchanged / renamed, and the step list.

## Test connection

Checks the key, that the assistant exists, that every synced tool is still attached (someone may have removed one in Vapi), and that the
backend accepts a tool call with the connection secret. Use it after a redeploy or if voice stops working. A Render free instance can take
up to a minute to wake; the test says so if the backend didn't answer.

## Replace Vapi account

For moving to another Vapi account (for example a different login with its own credits). Tara keeps exactly **one** active account.

1. Click **Replace Vapi account**, enter the new keys, tick the confirmation box. The dialog lists what is removed and what is kept.
2. The **new** key is validated first. If it's rejected, the current account stays connected and nothing changes.
3. Then the old connection is removed from Tara: its encrypted keys, assistant link, tool mappings, sync history and its connection
   secret. Tools left in the old account can no longer call Tara (their secret is no longer accepted).
4. **Nothing is deleted in the old Vapi account.** Its assistant and tools remain there; delete them yourself in Vapi if you want.
5. **Nothing is deleted in Supabase**: conversations, student profiles, enquiries, assistance requests and history are untouched.
6. Choose Option A or B for the new account. The student page's voice button switches to the new public key and assistant automatically.

The history panel records who connected, synced, replaced or disconnected and whether it worked (no secrets).

## Disconnect Vapi

Removes the connection from Tara after confirmation. Nothing is deleted in Vapi or Supabase. The voice button is hidden until you connect
again (or falls back to `VAPI_PUBLIC_KEY` / `VAPI_ASSISTANT_ID` if those are still set in the environment).

## Security

- The private key is used only by the backend, as the bearer credential to Vapi. It is **encrypted at rest** (Fernet) with
  `INTEGRATION_ENCRYPTION_KEY` (or, if unset, a key derived from `SESSION_SECRET`), never logged, never returned by any API, never sent to
  the browser. The page shows only its last four characters and a fingerprint.
- The public key is shown and is sent to the browser — that's its purpose (Vapi Web SDK).
- Each connection gets its own random webhook secret (encrypted at rest), which Vapi sends as `x-vapi-secret`. Replacing or
  disconnecting retires it.
- Only the admin role can use these endpoints. In production they are unavailable until `ADMIN_PASSWORD` is set.
- Destructive steps (replace, disconnect, switching the linked assistant) require explicit confirmation. Tara has no feature that deletes
  anything in Vapi.
- The database allows exactly one connection row (`id = 'active'` check constraint).

## Environment-only setup (optional)

`backend/scripts/setup_vapi.py` still works for automation: it uses the same tool definitions and assistant defaults, driven by
`VAPI_PRIVATE_KEY`, `VAPI_WEBHOOK_SECRET` and `VAPI_ASSISTANT_ID`. If a dashboard connection exists, it takes precedence for the voice button.
Don't run both against the same assistant with different secrets.

## Troubleshooting

| What you see | Meaning and fix |
|---|---|
| "Vapi rejected the private API key (401)" | Wrong key, or the public key pasted as the private one. |
| "A different Vapi account is already connected" | Use Replace Vapi account. |
| "No assistant with this ID exists in the connected Vapi account" | The ID is from another account or mistyped. |
| Backend test: "refused the connection secret (401)" | The backend URL points at a different deployment, or the encryption key changed. Check the URL; replace the account if needed. |
| Backend test: "Could not reach …" | The backend is asleep or the URL is wrong. Wait a minute and test again. |
| "The stored Vapi key cannot be decrypted" | `INTEGRATION_ENCRYPTION_KEY` or `SESSION_SECRET` changed. Replace the account to re-enter the keys. |
| "The Vapi Integration Manager needs ADMIN_PASSWORD" | Set it on Render and redeploy. |

## What was tested, and what wasn't

All of the above is tested against an in-process **fake Vapi API** (`backend/tests/fake_vapi.py`): 21 backend tests and a 32-check browser
test drive Option A, Option B (including settings preservation and name conflicts), idempotent sync, retired tools, replacement A → B
(old secret refused, nothing deleted remotely, Supabase history intact), disconnect, roles, encryption and error states.

**Not tested against the real Vapi API**, because no Vapi credentials were available in this environment. The fake follows Vapi's
documented request and response shapes; the first real connection is the remaining check (see KNOWN_LIMITATIONS.md).
