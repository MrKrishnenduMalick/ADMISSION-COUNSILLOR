# Implementation audit (final upgrade, December 2026)

Source: the delivered project of 5 December 2026 (`Tara_Adamas_Final_Project.zip`). The upload referenced in the request,
"Tara_Adamas_Final_Project (1).zip", was not attached, so the delivered ZIP was used as the source of truth. No GitHub repository was
cloned, pulled, pushed or changed. Before any change, the baseline was re-verified: 405 backend tests passing; scenario library 2,040
unique (1,903 admissions + 137 wellbeing) and 3,680 parameter variants.

## 1. Already implemented and working (preserved)

Decision engine (parsing, intents, eligibility, finance, recommendations, comparisons, careers, roadmap, facts and corrections), the 2027-28
knowledge base with sources, wellbeing and crisis safety with private storage, the consent-based human-assistance workflow, the staff
dashboard (overview, request queue, conversations with decision trail), shared-password staff sign-in, the scenario library and oracle,
migrations 001–005, the CLI Vapi sync (`setup_vapi.py`), the text and voice channels.

## 2. Partially implemented → improved

| Area | Before | Now |
|---|---|---|
| Vapi setup | CLI + environment variables only | Dashboard Integration Manager (one account, encrypted, create / connect existing / sync / test / replace / disconnect); CLI kept and shares the same definitions |
| Webhook secret | One environment secret | Per-connection secret, rotated on replacement; environment secret still accepted |
| Languages | A few Hinglish words | English, Devanagari Hindi, romanised Hindi, Hinglish: detection, understanding, replies in the user's language for safety, assistance, hostel, what-if and greetings |
| Hostel / parent | General hostel facts, a safety handler | A counselling module: speaker and concern, verified facts only, unpublished topics named, labelled advice, one follow-up, consented call back; 22 concern types |
| Mentor questions | Separate single answers | Multi-constraint plans with budget fit; what-if and counterfactual on a copy of the profile; compact voice comparisons |
| Psychology | 17 topics | + cognitive dissonance, classical and operant conditioning, memory and forgetting, attention |
| Request status | Status + notification fact | Derived stage (7 steps), `pending` while sending, staff retry |
| Roles | One staff password | Staff and admin roles; Vapi management admin-only |
| Production storage | Could fall back to memory | Refuses writes (503) without Supabase; `/health` 503; failed writes not kept in memory |
| Dashboard | Overview, requests, conversations | + Vapi page, Tool logs page, search on requests and conversations, channel filter |

## 3. Missing or not verified → done or reported

- Vapi Integration Manager, encrypted credentials, tool ownership and conflict handling, single-account replacement: **done**, tested
  against a fake Vapi API.
- Mentor evaluation (50 questions, English + Hindi): **done** (docs/MENTOR_EVALUATION.md).
- Hostel facts re-verified against the official hostel page on 5 Dec 2026: **done**; unpublished topics listed in `knowledge/hostel.py`.
- Vapi recording and retention review: **done** (PSYCHOLOGICAL_SAFETY.md); new assistants don't record audio.
- **Not verified (blocked):** live Vapi API, live Supabase project, real calls, Hindi speech recognition, how Vapi's model phrases
  answers aloud. No credentials were available. See TESTING.md.

## Bugs found and fixed along the way

- Vapi tool results longer than 3,800 characters were cut mid-JSON (pre-existing); now shortened without breaking the JSON.
- A missing database in production was hidden by the tool runner's catch-all; now surfaces as 503.
- "What if I had 80%" was recorded as a contradiction of the real marks, and "if I had taken PCM instead of commerce" overwrote the real
  subjects; both now go to the what-if path and the record is untouched.
- The Devanagari word for bus matched inside "सबसे" and added a transport answer; Devanagari glosses now need word boundaries.
- "Difference between stress and clinical anxiety" also triggered a course comparison.
- A browser test had a race (checked for the sign-in form before the page rendered).
