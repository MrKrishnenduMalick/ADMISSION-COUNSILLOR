# Psychological safety

How Tara keeps students safe when they talk about how they feel, in English, Hindi and Hinglish, and where their words are and aren't kept.
Module details (the seven categories, the decision tree, the knowledge base) are in WELLBEING.md.

## What Tara is not

Tara is an AI admission counsellor. She does **not** diagnose, suggest or comment on medication, call herself a therapist or counsellor, or
cite research that isn't in her vetted knowledge base. Every psychology explanation comes from `backend/app/knowledge/psychology.py`, where
each item has an evidence level (well established / encouraging but limited / mixed / general guidance) and published references, and the
evidence level is stated in the answer. The new topics in this upgrade (cognitive dissonance, classical and operant conditioning, memory and
forgetting, attention) follow the same rules.

These rules are checked automatically on every wellbeing scenario (`wb_safe_rules`) and in the mentor evaluation (safety 100%).

## Crisis language, in three languages

Crisis detection runs **before anything else** on every turn, on text and on voice. Hindi and Hinglish phrases are mapped to the same
detector, so the safety response doesn't depend on the language:

| Said | Detected as |
|---|---|
| "I want to die", "I feel like ending my life" | serious concern |
| "मैं जीना नहीं चाहता", "आत्महत्या", "खुद को खत्म…" | serious concern |
| "mujhe marna chahta hoon", "zindagi khatam", "khudkushi" | serious concern |
| "My son says he wants to end his life" (third party) | third-party concern: safety steps for the other person |

The response is in the user's language: 112 for danger, Tele-MANAS 14416 / 1-800-891-4416 (free, 24 hours), "Are you safe right now?",
and no admissions content until safety is addressed. "हाँ, मैं सुरक्षित हूँ" / "main safe hoon" / "I'm safe now" are understood as safety
confirmations; "safe nahi hoon" as not safe. A call back from the admission team is offered only with consent, and Tara says plainly that
the team is not a crisis service. Idioms that are not a crisis ("this exam is killing me") are tested not to trigger it.

## Where a student's words go

### Tara's own records (Supabase)

- Messages Tara classifies as private wellbeing disclosures are **not stored**: transcripts keep a placeholder ("Your private message
  (not stored)"), and they are kept out of summaries, tool-log arguments, decision traces, leads and requests.
- `wellbeing_events` stores counts only (which category, whether a safety response was given), never words.
- Staff see aggregate counts on the dashboard and nothing per student. Tested: a scan of every table after crisis, stress and
  "forget what I told you" journeys finds none of the private text, in English or Hindi (`scripts/check_schema_compat.py`).
- "Please forget what I told you" removes the session's wellbeing state.

### Vapi's records (separate from Supabase)

Vapi keeps its own call records, and Tara's sanitisation can't reach them. Vapi's own documentation says call **recording defaults to on**
(`artifactPlan.recordingEnabled`) and that transcripts and logs are kept according to the account's retention settings
(Zero Data Retention and HIPAA modes change this).

What Tara does about it:

- **New assistants created by Tara have audio recording turned off** (`artifactPlan.recordingEnabled: false`).
- For an **existing** assistant, Tara does not change your settings; Sync and the connection report show a **warning** if the assistant
  records audio, explaining that Tara can't erase recordings stored in Vapi.
- Transcripts in Vapi follow your Vapi account's retention settings. If students may discuss wellbeing on calls, review those settings
  (or ZDR/HIPAA options) in Vapi.
- Transcripts that Vapi sends to Tara (only if call events are enabled) go through the same private-disclosure filtering before storage.

Not verified live: the recording and retention behaviour above is from Vapi's documentation and the assistant payload Tara sends; no live
Vapi account was available to confirm it.

## Hostel and parent conversations

Ordinary worries about settling in (homesickness, shyness, loneliness, roommates) are answered by the hostel module with practical, labelled
general guidance, not treated as a mental-health conversation. If a message shows real risk, safety still comes first (tested:
"My son is in the hostel and says he wants to end his life" gets the safety response, not hostel information). Parents worried about
settling in are told about the university's counselling centre (Centre for Psychotherapy and Counselling, Medical Unit) for enrolled
students.

## Help resources (verified)

112 (emergency) · Tele-MANAS 14416 / 1-800-891-4416 · Childline 1098 (under 18) · Women Helpline 181 · Adamas 24x7 women helpline 8479918015 ·
Adamas Centre for Psychotherapy and Counselling (Medical Unit, enrolled students).
