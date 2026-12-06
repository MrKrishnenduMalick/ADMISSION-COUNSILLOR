-- Tara v2: single assistant, human-assistance requests, provenance, decision traces, 2027-28 knowledge.
-- Additive and idempotent: no existing table or column is dropped. Run after 001_schema.sql and 002_seed.sql.

-- ---------------------------------------------------------------- knowledge
alter table courses add column if not exists offering_status text;       -- listed_2027 | not_listed_2027
alter table courses add column if not exists fee_cycle text;             -- e.g. 2027-28
alter table courses add column if not exists official_fee_name text;
alter table knowledge_base add column if not exists source_id text;
alter table knowledge_base add column if not exists cycle text;
-- earlier versions allowed a 'secondary' (third-party) status; v2 no longer uses third-party sources
alter table knowledge_base drop constraint if exists knowledge_base_verification_status_check;
alter table knowledge_base add constraint knowledge_base_verification_status_check
  check (verification_status in ('verified','official_no_detail','general_guidance','unknown','secondary'));

create table if not exists knowledge_sources (
  id text primary key,
  title text not null,
  url text,
  cycle text,
  published_or_modified date,
  last_verified date,
  status text check (status in ('current','superseded','partial','unreadable')),
  notes text,
  created_at timestamptz default now()
);

create table if not exists knowledge_conflicts (
  id text primary key,
  topic text not null,
  summary text not null,
  source_ids jsonb default '[]',
  tara_says text,
  created_at timestamptz default now()
);

-- ---------------------------------------------------------------- conversations (session persistence)
alter table conversations add column if not exists state jsonb;                 -- full session snapshot for resume/rehydration
alter table conversations add column if not exists journey_stage text;
alter table conversations add column if not exists journey_progress integer;
alter table conversations add column if not exists assistance_refs jsonb default '[]';
alter table conversations add column if not exists updated_at timestamptz;
create index if not exists conversations_status_idx on conversations(status);

alter table leads add column if not exists phone_hash text;
alter table leads add column if not exists phone_last4 text;
alter table leads add column if not exists consent_contact boolean default false;
create unique index if not exists leads_phone_hash_uidx on leads(phone_hash) where phone_hash is not null;

-- ---------------------------------------------------------------- human assistance requests
create table if not exists assistance_requests (
  id text primary key,
  reference text not null unique,                     -- TARA-YYMMDD-XXXXX
  session_id text,
  channel text,
  source text,
  status text not null default 'pending' check (status in ('pending','in_progress','resolved','closed')),
  priority text not null default 'normal' check (priority in ('high','medium','normal')),
  reason_code text not null,
  reason text,
  summary text,
  student_name text not null,
  phone text not null,                                -- E.164; visible to authenticated staff only (RLS, service role)
  phone_hash text not null,
  phone_last4 text,
  email text,
  preferred_callback_time text,
  preferred_window text,
  consent_contact boolean not null default false,
  consent_at timestamptz,
  -- independent states: none implies another
  notification_status text not null default 'not_configured' check (notification_status in ('not_configured','delivered','failed')),
  notification_attempted_at timestamptz,
  notification_error text,
  assigned_to text,
  assigned_at timestamptz,
  callback_scheduled_at timestamptz,
  resolved_at timestamptz,
  profile jsonb default '{}',
  created_at timestamptz default now(),
  updated_at timestamptz default now(),
  constraint consent_required check (consent_contact = true)
);
create index if not exists assistance_requests_status_idx on assistance_requests(status, priority);
create index if not exists assistance_requests_phone_idx on assistance_requests(phone_hash);
-- at most one OPEN request per contact (duplicate prevention at the database level too)
create unique index if not exists assistance_requests_one_open_per_contact
  on assistance_requests(phone_hash) where status in ('pending','in_progress');

create table if not exists assistance_request_events (
  id text primary key default gen_random_uuid()::text,
  request_id text not null references assistance_requests(id) on delete cascade,
  event_type text not null,                           -- recorded | notification_* | status_changed | assigned | callback_scheduled | note_added | ...
  actor text not null,                                -- 'tara', 'system', 'student' or the staff member's name
  from_value text,
  to_value text,
  note text,
  created_at timestamptz default now()
);
create index if not exists assistance_request_events_req_idx on assistance_request_events(request_id, created_at);

create table if not exists assistance_request_notes (
  id text primary key default gen_random_uuid()::text,
  request_id text not null references assistance_requests(id) on delete cascade,
  author text not null,
  note text not null,
  created_at timestamptz default now()
);

create table if not exists contact_suppressions (
  id text primary key,
  phone_hash text not null unique,
  phone_last4 text,
  reason text,
  session_id text,
  created_at timestamptz default now()
);

-- ---------------------------------------------------------------- audit of decisions
create table if not exists decision_traces (
  id text primary key default gen_random_uuid()::text,
  session_id text,
  turn integer,
  intent text,
  trees jsonb,
  tools jsonb,
  checks jsonb,
  evidence_ids jsonb,
  status text,
  next_question text,
  uncertainty jsonb,
  created_at timestamptz default now()
);
create index if not exists decision_traces_session_idx on decision_traces(session_id, created_at);

-- ---------------------------------------------------------------- deprecated (kept, not dropped)
comment on table transfer_events is 'DEPRECATED in Tara v2: there are no transfers. Kept so historical rows are not lost.';

-- ---------------------------------------------------------------- security: server-side access only
alter table knowledge_sources enable row level security;
alter table knowledge_conflicts enable row level security;
alter table assistance_requests enable row level security;
alter table assistance_request_events enable row level security;
alter table assistance_request_notes enable row level security;
alter table contact_suppressions enable row level security;
alter table decision_traces enable row level security;
drop policy if exists "public read sources" on knowledge_sources;
create policy "public read sources" on knowledge_sources for select using (true);
-- No policies on personal-data tables: only the service-role key (used by the FastAPI backend) can read or write them.
