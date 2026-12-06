# Known limitations

## Not verified live (blocked: no credentials in this environment)
- **Vapi API.** The Integration Manager (connect, create assistant, connect existing, sync, test, replace, disconnect) was tested end to end
  against a fake Vapi API that follows Vapi's documented request and response shapes, not against the real service. The first real
  connection is the remaining check. If Vapi rejects a field or returns a different shape, the dashboard shows the step that failed and
  Vapi's message; nothing is reported as done unless Vapi confirmed it.
- **Real calls.** How Vapi's hosted model phrases tool results aloud (including in Hindi), whether it always passes the caller's exact words
  to `counsel_student`, and how well Deepgram's multilingual model transcribes Hindi and Hinglish speech are unmeasured. The backend
  enforces the rules regardless: eligibility, figures and request states come only from tools.
- **Vapi recording and retention.** New assistants are created with audio recording off and existing ones are warned about, based on
  Vapi's documentation. Transcript retention follows your Vapi account settings and was not verified.
- **Supabase.** The SQL (001–007) was tested on PostgreSQL 16, twice for idempotency, and every row the application writes was inserted into
  that schema; the PostgREST client was tested against mocks, not your project.
- **Team notifications.** Delivery to a real Slack, Teams or email webhook wasn't tested; failure, "pending" and retry were tested against a
  closed port. Without `TEAM_NOTIFY_WEBHOOK_URL`, nobody is alerted automatically and Tara never claims otherwise.

## Languages
- **English, Hindi (Devanagari), romanised Hindi and Hinglish** are understood through a hand-built lexicon, not a language model. Common
  admissions, hostel, money, feelings and crisis vocabulary is covered; unusual words or spellings can be missed. Bengali is not supported
  (postponed by request); Bengali script is treated as unknown and answered in English.
- **Reply language in text chat.** Safety and crisis messages, the human-assistance flow, hostel and parent counselling, greetings and
  what-if results are hand-written in Hindi and Hinglish. Eligibility explanations, fee details and multi-constraint plans are given in
  English with a one-time note in the user's language (about a third of Hindi/Hinglish mentor-evaluation runs). In voice, Vapi's model is
  told which language to answer in.

## Mentor reasoning
- **Rules, not open-ended reasoning.** Multi-constraint plans, comparisons and what-ifs are assembled from the engine's facts (eligibility,
  official fees, scholarship bands, budget arithmetic). Questions outside those patterns get the engine's ordinary answers.
- **What-ifs** cover marks, subjects/stream and entrance scores. Other hypotheticals ("what if I take a gap year") are not modelled.
- **Evaluation.** The 50-question suite and the engine were improved together (first full run 152/194, now 194/194). The 10 held-out
  questions (7/10 on first run, 10/10 after fixes) are a better guide to generalisation than the 100%.

## Hostel and parent counselling
- Only facts on the official hostel and home pages are stated. Hostel and mess fees, capacity and allotment, room-mate choice, security
  staff or CCTV, entry/exit or curfew, visiting rules, laundry, doctor hours, study rooms and parent updates are **not published**, and Tara
  says so and offers the helpdesk or a call back. When the university publishes them, add them to `backend/app/knowledge/hostel.py`.

## Wellbeing module
- **Not a clinical service.** General, evidence-graded information and supportive responses; Tara points to qualified help and cannot
  assess risk like a professional or send help.
- **Rule-based detection errs towards safety.** Unusual or indirect phrasings can be missed; some ordinary sentences may trigger the safety
  response.
- **The Adamas counselling centre** is described from the university's page, which doesn't say whether prospective students can use it.
- **Knowledge needs review** periodically by someone qualified.

## Decision engine and data
- **At most three topics per turn**; direct factual questions first.
- **Ambiguous official rules** ("relevant UG", "respective subjects") are left to the admissions office.
- **2027-28 data.** 81 programmes on the official fee schedule; four catalogue programmes not on it are never recommended or priced.
  Unpublished: hostel and mess fees, transport fees, application fee and deadline, placement percentages and salaries.
- **Shared data.** The scenario oracle and the mentor evaluator read the same official CSV as the engine (the evaluator does its own
  arithmetic); a mistake in the data file itself would not be caught.

## Scenario library
- Strict deduplication: language versions and wording changes are parameter variants, not new scenarios. See SCENARIO_COVERAGE_REPORT.md.
- Some decision areas have only a few distinct paths (lateral entry, fee lookups).

## Operations
- **Shared passwords with two roles** (staff, admin), each person types their name. Not individual accounts or SSO.
- **One Vapi account** by design; Tara never deletes anything in Vapi. Old assistants and tools after a replacement are yours to remove.
- **Rate limits are in memory per process.** With several backend instances, each has its own counters.
- **Render free tier.** The first request after idling can take tens of seconds; the Vapi backend test allows 45 s and says so.
- **Encryption key.** Changing `INTEGRATION_ENCRYPTION_KEY` (or `SESSION_SECRET` when no explicit key is set) makes the stored Vapi key
  unreadable; the dashboard says so and you re-enter the keys with Replace.
