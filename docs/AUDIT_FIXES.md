# Audit issues and what was done

_Phase 3 audit (December 2026, earlier delivery). The final upgrade's audit is in [IMPLEMENTATION_AUDIT.md](IMPLEMENTATION_AUDIT.md)._

## A. The 16 items in Part 13

| # | Issue | Fix | Evidence |
|---|---|---|---|
| 1 | Literal `\n\n` in counselling replies | Replies are joined with real paragraph breaks. The web view splits paragraphs, and voice text is rebuilt as sentences | API and E2E transcripts; voice-format check on 1,903 scenarios |
| 2 | Dashboard analytics mismatch | The overview is computed live from stored conversations, requests and leads, with no hard-coded figures. The transfer metrics were replaced by assistance-request metrics (open, unassigned, high priority, notified, callbacks booked, resolved) | `/api/dashboard/overview`; dashboard screenshot; browser check "dashboard shows 1 open request" |
| 3 | Missing human-assistance banner | The student page shows a request card. It is read back from the database: reference, waiting or picked up, booked call time, masked phone | Browser checks "request card shows not assigned", "student sees assignment / booked call / masked phone only" |
| 4 | References not unique | `TARA-YYMMDD-XXXXX` from an unambiguous 32-character alphabet, checked for uniqueness in the store, plus a unique index in the database | `test_tools_and_api` reference tests; migration 003 |
| 5 | No persistent requests or queue | `assistance_requests` with events and notes (migration 003). `/requests` page with filters, detail, status, priority, assignee, callback time and notes | Request-update tests; E2E journey 11; browser staff checks |
| 6 | Repeated human-assistance behaviour | The first explicit request gets the offer immediately, with permission asked. Exceptions and unresolved questions are offered after a repeat. A duplicate open request returns the existing reference. Do-not-contact is honoured | ASSIST library category (249 unique, all passing); duplicate and suppression tests |
| 7 | Obsolete specialist agent | `engine/specialist.py` and `SPECIALIST_PROMPT` removed after a dependency check. The `request_specialist` intent now routes to the consent-first offer | `grep` shows no live references; tests assert only `agent: "tara"` replies |
| 8 | Transfer tools in Vapi config | Tools come only from the registry (`VAPI_TOOLS`, 30 tools, no transfer or handoff). `setup_vapi.py --verify` fails if one is attached, and `--prune-legacy` deletes old ones | `test_vapi_setup.py` (mocked Vapi) |
| 9 | Transfer prompts and misleading docs | Prompt rewritten ("You are the only assistant… never transfer the call"). README, evaluation report and deployment docs rewritten | Prompt test; docs |
| 10 | Tests expecting transfers | Evaluator and scenarios now measure consent-first assistance offers (`assistance_offered` / `expected_assistance`) and fail on any transfer claim | 131/131 hand-written scenarios; hallucination guards |
| 11 | Unused legacy code | Removed: specialist module, transfer, handoff and case tools, `squad.json`, `specialist_assistant.json`. Kept on purpose: the `transfer_events` table (historical rows; marked deprecated) and the `conversations.transferred` column (no data loss) | Migration 003 comment; `vapi/` contains only `assistant.json` and `tools.json` |
| 12 | Session persistence | The full session snapshot is saved in `conversations.state` and rehydrated after a restart or on another server instance; the browser keeps a continue code | Rehydration and resume tests; E2E journey 12; browser resume check |
| 13 | Unsecured dashboard and webhook | Staff sign-in with HMAC-signed tokens and a rate limit; every dashboard and personal-data route requires it. The Vapi endpoints check `x-vapi-secret`. Production fails closed. RLS is on, with no public policies for personal data | Auth, rate-limit, webhook and fail-closed tests; browser "requires sign-in"; RLS check on Postgres |
| 14 | Inconsistent environment variables | One `Settings` with validation (errors in production, warnings otherwise). Legacy names are still read. `render.yaml` and both `.env.example` files match | Config tests; `/health` |
| 15 | Error handling and logging | Request log with path and request id only, no bodies. Personal data redacted in tool logs. Store errors are counted and shown on the dashboard. A friendly reply if the engine fails | Redaction test; store-failure test |
| 16 | Other reproducible bugs | See part B | Regression tests named in part B |

## B. Defects found while implementing and testing (all fixed, all with regression tests)

Found by the generated library, the end-to-end journeys or the browser run, not by reading code:

| Defect | Effect on a student | Regression test |
|---|---|---|
| "HS" abbreviation rewrote "Maths" to "matclass 12" | Anyone who typed "Maths" lost Mathematics and was told they weren't eligible for B.Tech | `test_maths_is_not_mangled_by_hs_abbreviation` |
| Crisis phrasings such as "ending my life" or "want to die" were not recognised | No crisis line (112 / Tele-MANAS 14416) was given | `test_crisis_language_always_gets_crisis_lines` (5 phrasings) |
| "92 percentile" read as 92% marks; CLAT after the score ignored | Wrong merit band; CLAT scholarship missed | `test_percentile_is_not_percentage_and_clat_reverse_order` |
| Graduation % after "B.Sc in Physics …" filed as Class 12 or as a subject mark | PG eligibility asked again for a mark the student had given | ELIGPG library category (121/121) |
| Subjects listed in a background taken as the target programme | Eligibility checked for a programme nobody asked about | `test_subjects_in_background_are_not_target_programmes` |
| Subjects studied recorded as stated interests | "Your interest in research" invented; unrelated programmes suggested | `test_subjects_studied_are_not_stated_interests` |
| "Careers" (plural) not recognised | A career question answered with an eligibility verdict | `test_career_question_with_plural_is_career_intent` |
| Follow-ups used an earlier, superseded shortlist | Fees quoted for the wrong programme | JRNY "fees" follow-ups (all passing) |
| Cheaper alternatives ignored eligibility | A PCM student offered Medical Lab Science (needs Biology) | CHEAP library category |
| Subjects asked when the programme has no subject rule | An unnecessary question after "Eligible" | ELIGMISS library category |
| Unpublished amounts (application fee, transport) answered with a fee range | Not honest about an unknown | INFO library category; repeat-ask offers to record the question |
| Diploma holders checked against Class 12 rules | Lateral entry (2nd year) not mentioned | `diploma_lateral_note` check in journeys |
| "Graduated from Adamas" never detected | The higher MBA amount for Adamas graduates never applied | `test_adamas_graduate_detected_past_tense_only` |
| Seat-booking question answered with a fee range | The Rs 60,000 booking terms weren't given | `test_booking_amount_answered_from_2027_policy` |
| "I'm a parent." prefix hid verified facts | "I don't have verified information" for things Tara knows | `test_parent_prefix_does_not_hide_verified_facts` |
| A direct factual question starved by inferred concerns (3-handler limit) | "Is Adamas recognised?" went unanswered | E2E journey 8 |
| A request-status question also treated as an application-status question | Profile set to "applied"; asked "which programme did you apply for?" | `test_request_status_question_is_not_an_application_status` |
| Voice summariser replaced the answer with a list of names | Callers didn't hear fees, scholarship amounts or the truthful request status | `test_voice_text_keeps_the_figures_callers_need`, `…_keeps_truthful_assistance_status…`; 1,903 voice runs |
| Profile kept a partial name while the request had the full name | The dashboard showed different names for one student | `test_confirmed_assistance_name_becomes_profile_name` |
| "Someone from the admission team" stored as the student's location | "Location: The Admission Team" in the profile | `test_location_not_taken_from_admission_team_phrase` |
| "Machine learning" tagged as manufacturing | Mechanical programmes in an AI shortlist | `test_machine_learning_is_not_manufacturing` |
| Every conversation mentioning a course created an anonymous "lead" | Lead counts doubled; leads without consent | `test_leads_only_from_consented_requests` |
| Staff couldn't clear an assignee or callback time | A stale assignment couldn't be undone | Request-update API (`exclude_unset`) |
| Callback times shown in the viewer's timezone | 5:30 pm IST showed as 12:00 pm on a UTC device | Browser check "callback shown in India time" |
