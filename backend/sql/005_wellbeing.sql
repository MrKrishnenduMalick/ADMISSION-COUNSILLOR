-- Tara wellbeing module: a restricted, content-free audit of wellbeing conversations.
-- Additive and idempotent. Run after 003_tara_v2.sql.
--
-- What is stored: category, risk level, response path, whether safety resources were given. NEVER the student's words.
-- Transcripts store a placeholder instead of private messages; summaries, tool logs, leads and decision traces carry no
-- wellbeing content. Rows can be erased by the student ("forget what I told you"), which deletes them by session.

create table if not exists wellbeing_events (
  id text primary key default gen_random_uuid()::text,
  session_id text not null,
  channel text,
  tier text not null check (tier in ('general_psychology','academic_psychology','career_psychology','everyday_emotional',
                                     'wellbeing_concern','serious_concern','emergency')),
  risk text not null check (risk in ('none','low','moderate','high','imminent')),
  subject text check (subject in ('self','other','child')),
  path text not null,               -- e.g. information, academic, everyday, concern, serious, crisis, crisis_third_party, safe_confirmed, *_boundary
  boundary text,                    -- diagnosis | medication | identity
  resources_given boolean not null default false,
  created_at timestamptz default now()
);
create index if not exists wellbeing_events_session_idx on wellbeing_events(session_id);
create index if not exists wellbeing_events_created_idx on wellbeing_events(created_at);

-- Server-side access only: RLS on, no policies. The dashboard shows aggregate counts, never per-student rows.
alter table wellbeing_events enable row level security;

comment on table wellbeing_events is 'Restricted, content-free wellbeing audit (category and risk only). No message text is ever stored here.';

-- The human-assistance queue accepts the new reason code.
comment on column assistance_requests.reason_code is 'explicit_request | callback_request | exceptional_admission_decision | official_authority_required | unresolved_after_attempts | unverified_information | high_risk | wellbeing_support';
