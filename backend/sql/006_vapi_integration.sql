-- Vapi Integration Manager: the single active Vapi connection and an audit trail of integration actions.
-- Additive and idempotent. Run after 005_wellbeing.sql.
--
-- Secrets: private_key_enc and webhook_secret_enc are Fernet ciphertexts (key: INTEGRATION_ENCRYPTION_KEY, or derived
-- from SESSION_SECRET). Plaintext keys are never stored. Server-side access only: RLS on, no policies.

create table if not exists vapi_integration (
  id text primary key check (id = 'active'),          -- exactly one active connection
  public_key text,
  private_key_enc text,
  key_hint text,                                     -- last 4 characters, for display
  key_fingerprint text,                              -- salted hash; identifies the account without revealing the key
  server_url text,
  webhook_secret_enc text,
  secret_created_at timestamptz,
  assistant_id text,
  assistant_name text,
  assistant_mode text check (assistant_mode is null or assistant_mode in ('created','existing')),
  assistant_status text,
  attach_events boolean not null default false,
  tool_map jsonb not null default '{}'::jsonb,       -- internal tool name -> {id, vapi_name, version, secret_fp}
  last_sync_at timestamptz,
  last_sync_ok boolean,
  last_sync_report jsonb,
  last_test_at timestamptz,
  last_test_ok boolean,
  last_error text,
  connected_at timestamptz,
  connected_by text,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);
alter table vapi_integration enable row level security;
comment on table vapi_integration is 'The single active Vapi connection (row id = active). Credentials encrypted; never exposed to the browser.';

create table if not exists vapi_integration_audit (
  id text primary key default gen_random_uuid()::text,
  action text not null,                              -- connect | create_assistant | connect_existing | sync | test | disconnect | replace
  actor text,
  ok boolean not null,
  detail text,
  account_fingerprint text,
  assistant_id text,
  created_at timestamptz default now()
);
create index if not exists vapi_integration_audit_created_idx on vapi_integration_audit(created_at);
alter table vapi_integration_audit enable row level security;
comment on table vapi_integration_audit is 'Who connected, synced, replaced or disconnected Vapi, and whether it worked. No secrets.';
