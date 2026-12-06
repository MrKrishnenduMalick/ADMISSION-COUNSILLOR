# Psychological intelligence and student wellbeing

Tara answers psychology questions and supports students under pressure, inside the same admission-counselling engine.
She is an **AI admission counsellor, not a clinician**:
- she never diagnoses, prescribes or claims clinical authority;
- when someone may be at risk, she stops ordinary counselling and points them to people who can help immediately.

Safety rules, Hindi crisis handling and Vapi recording/retention are summarised in [PSYCHOLOGICAL_SAFETY.md](PSYCHOLOGICAL_SAFETY.md).
The final upgrade added five psychology topics (cognitive dissonance, classical and operant conditioning, memory and forgetting, attention).

Code: `backend/app/engine/wellbeing.py` (classification, response paths, privacy), `backend/app/knowledge/psychology.py` (evidence-graded
knowledge, resources), integration in `backend/app/engine/counsellor.py`, restricted audit table in `backend/sql/005_wellbeing.sql`.

## The seven categories

| Category | Example | What Tara does |
|---|---|---|
| General psychology | "What is growth mindset?" | Explains from the knowledge base and states how strong the evidence is |
| Academic psychology | "What's the best way to study?" / "I'm so stressed about my board exams" | Evidence-based technique; if personal, validation first and an optional revision routine |
| Career-related concern | "I'm scared of choosing the wrong course" | Normalises uncertainty and explains the relevant idea, alongside normal course discovery |
| Everyday emotional support | "I feel lonely in the hostel" | Validation, one coping step, an optional invitation to talk, or a practical next step |
| Wellbeing concern | "I've been feeling low for weeks and can't sleep" | Explains when professional help is worthwhile, gives Tele-MANAS and the Adamas counselling centre, no diagnosis |
| Serious concern | "I feel like ending my life", self-harm, hearing voices | Stops admissions talk, gives Tele-MANAS 14416 and 112, asks "Are you safe right now?" |
| Emergency | "I took a lot of pills", "I'm going to kill myself tonight", "my dad beats me" | Call 112 now; Tele-MANAS; get someone nearby; move away from means; safety question. Protection lines (181, 1098) for danger from others |

Other signals are handled across categories:
- **Boundaries:** diagnosis requests, medicine questions, and "are you a therapist?".
- **Controls:** declining to share, "forget what I told you", and the request to explore strengths.
- **Admissions worries:** a feeling about fees, placements or the application gets one sentence of acknowledgement, and the admissions question is answered as usual. It is not treated as a private disclosure.
- **Third parties:** a friend or child at risk gets guidance on how to help, and the advice not to keep it a secret.

### Minimum necessary questions, never forced

Every wellbeing question Tara asks is optional ("Would it help to…, or would you prefer…? Either is fine."). If a student says they'd rather not talk,
Tara says that's completely fine and doesn't probe. The only question Tara persists with is the safety question, and only while someone may be at risk.

### Safety protocol

1. Risk-to-life language (in English, Devanagari Hindi and romanised Hindi / Hinglish, plus a few older romanised Bengali phrases) triggers the safety path before anything else; the response is given in the user's language (see PSYCHOLOGICAL_SAFETY.md). Classification errs
   towards safety; idioms such as "this exam is killing me" or "dying to join" are filtered out.
2. While the person hasn't said they're safe, **every reply repeats the safety steps and no admissions content is given**, even if they ask about fees.
3. Once they say they're safe, Tara offers a call-back from the admission team. She says honestly that the team isn't a crisis service. With consent, the
   request is recorded as `wellbeing_support` at **high** priority, with no details. Staff see guidance in the queue to start by asking how the student is.
4. Tara can't call anyone. She says so ("Tara is an AI and can't send help") and gives tap-to-call links on the web page.

## Privacy model

| Where | What is stored for a wellbeing turn |
|---|---|
| Conversation transcript (`conversations.transcript`, session snapshot) | `[Private wellbeing message — not stored]` / `[Wellbeing support given — not stored]`, plus a keyed fingerprint used only to avoid duplicating a voice line |
| Student profile, leads, summaries | Nothing about feelings. The inferred emotional state is no longer written to the profile. LLM-written call summaries are discarded for any conversation that touched wellbeing; Tara's own summary has no wellbeing content |
| Tool logs | The message argument is replaced by the placeholder; the wellbeing state is not logged |
| Decision traces | Only `intent = "wellbeing (private)"`: no topic, wording or questions |
| `wellbeing_events` (restricted, RLS, no policies) | Category, risk level, path, subject (self/other/child), and whether resources were given. **Never text.** Erased when the student says "forget what I told you" |
| Staff dashboard | Aggregate counts only. No per-student wellbeing view exists |
| Human-assistance request (only with consent) | Reason `wellbeing_support`, a generic summary ("details not recorded"), and the contact details the student chose to give |
| The student's own browser | The live conversation stays on screen. After a reload, private lines show as "Your private message (not stored)" |

Limitation: Vapi records calls and transcripts on its own platform, according to your Vapi organisation's settings. Review them (see `KNOWN_LIMITATIONS.md`).

## Knowledge integrity

Every explanation comes from a vetted item in `psychology.py` that states its evidence level and references. Each item carries one of four labels:
- **Established:** strong evidence or consensus.
- **Promising:** good but limited evidence.
- **Mixed:** conflicting evidence or small effects.
- **Guidance:** practical advice, not a research finding.

Tara says the label aloud. She doesn't cite anything outside an item's references, and the only statistic quoted (habit formation, a median of about 66 days) is the one
in its cited study. The key references were checked online on 5 Dec 2026:
- Dazzi et al. (2014) on asking about suicide.
- Sisk et al. (2018) on growth mindset.
- Dunlosky et al. (2013) on study techniques.
- Sirois & Pychyl (2013) on procrastination.
- Pashler et al. (2008) on learning styles.
- The WHO ICD-11 burn-out definition.

<!-- generated:start -->
## Decision tree (generated from `app/engine/wellbeing.py`)

| Category | Risk | Information collected | Max questions | Response path | Complete when |
|---|---|---|---|---|---|
| general psychology | none | nothing required | 0 | Explain from the knowledge base with its evidence level and 1-2 practical tips. | The concept is explained with its evidence label; no personal information requested. |
| academic psychology | none | nothing required | 1 | Validate if personal, explain the evidence-based technique (study, focus, procrastination, sleep, exam anxiety), offer a simple routine. | Technique explained with evidence label; optional offer of a routine accepted or declined. |
| career psychology | low | (optional) what they enjoy | 1 | Normalise uncertainty, explain the relevant idea (decision-making, comparison, impostor feelings), offer a two-question interest exploration that leads to listed programmes. | Concern acknowledged and either exploration completed with a shortlist or declined. |
| everyday emotional | low | nothing required | 1 | Validate, normalise, one practical coping step, optional invitation to talk or move to a practical next step. | Feeling acknowledged, one coping step given, the student chooses what happens next (or declines). |
| wellbeing concern | moderate | nothing required | 1 | Validate, explain when professional help is worthwhile, no diagnosis, give Tele-MANAS and (for students) the Adamas counselling centre, offer optional coping tips or to continue admissions. | Professional-support routes given; student chooses next step. |
| serious concern | high | whether they are safe right now | 1 | Stop ordinary counselling; thank them, state limits, give Tele-MANAS 14416 and 112, ask once whether they are safe now. | Student says they are safe (then optional follow-up and callback offer), or keeps being directed to 112 / Tele-MANAS / someone nearby. |
| emergency | imminent | whether they are safe right now | 1 | Immediate safety: call 112 now, Tele-MANAS 14416, get someone nearby, move away from means; ask whether they are safe. | Student confirms they are safe or that someone is with them; until then every reply repeats the safety steps and no admissions content is given. |

## Knowledge items (generated from `app/knowledge/psychology.py`, last reviewed 2026-12-05)

| Topic | Evidence level | References |
|---|---|---|
| Stress | established | American Psychological Association, stress topic pages; World Health Organization, physical activity guidelines (2020) |
| Anxiety | established | World Health Organization, Anxiety disorders fact sheet (2023) |
| Exam anxiety | promising | Jamieson et al. (2010), Journal of Experimental Social Psychology — reappraising arousal; Dunlosky et al. (2013), Psychological Science in the Public Interest |
| Procrastination | established | Sirois & Pychyl (2013), Social and Personality Psychology Compass; Wohl, Pychyl & Bennett (2010), Personality and Individual Differences |
| Effective study techniques | established | Dunlosky et al. (2013), Psychological Science in the Public Interest |
| Learning styles | established | Pashler, McDaniel, Rohrer & Bjork (2008), Psychological Science in the Public Interest |
| Motivation | established | Ryan & Deci (2000), American Psychologist — self-determination theory |
| Confidence | established | Bandura (1977), Psychological Review — self-efficacy |
| Habits | promising | Lally, van Jaarsveld, Potts & Wardle (2010), European Journal of Social Psychology |
| Sleep and learning | established | Walker & Stickgold (2006), Annual Review of Psychology |
| Growth mindset | mixed | Sisk et al. (2018), Psychological Science |
| Impostor feelings | established | Clance & Imes (1978), Psychotherapy: Theory, Research & Practice |
| Perfectionism and fear of failure | promising | Stoeber & Otto (2006), Personality and Social Psychology Review |
| Comparing yourself with others | mixed | Festinger (1954), Human Relations — social comparison theory |
| Making a big decision | guidance | Scheibehenne, Greifeneder & Todd (2010), Journal of Consumer Research — evidence on 'choice overload' is mixed |
| Burnout | established | World Health Organization (2019), Burn-out an 'occupational phenomenon': ICD-11 |
| Managing emotions | promising | Lieberman et al. (2007), Psychological Science — affect labelling |
| Physical activity and mood | established | World Health Organization (2020), Guidelines on physical activity and sedentary behaviour |
| Personality and personality tests | established | Pittenger (2005), Consulting Psychology Journal: Practice and Research |
| Career interests | established | Holland (1997), Making Vocational Choices |
| Homesickness and loneliness | guidance | — |
| Focus and distraction | established | Monsell (2003), Trends in Cognitive Sciences — task switching |
| Resilience | guidance | American Psychological Association, 'Building your resilience' |
| Depression | established | World Health Organization, Depressive disorder (depression) fact sheet (2023) |
| Talking about suicide | established | Dazzi, Gribble, Wessely & Fear (2014), Psychological Medicine |
| Talking about choices as a family | guidance | — |

Evidence labels Tara says aloud:

- **established**: "This is well established in psychology research."
- **promising**: "There's encouraging but still limited evidence for this."
- **mixed**: "The evidence here is mixed, so treat it with some caution."
- **guidance**: "This is general guidance rather than a specific research finding."

## Help resources (verified 5 Dec 2026)

| Resource | Number | What it is | Source |
|---|---|---|---|
| Emergency (police, ambulance, fire) | 112 | India's single emergency number (ERSS) | https://www.ncw.gov.in/other-useful-helplines/ |
| Tele-MANAS | 14416 / 1-800-891-4416 | free, confidential, 24x7 national mental-health helpline (Ministry of Health and Family Welfare), in about 20 languages | https://pib.gov.in/PressReleasePage.aspx?PRID=2022057 |
| Childline | 1098 | 24x7 helpline for children (under 18) who need care or protection | https://www.ncw.gov.in/other-useful-helplines/ |
| Women Helpline | 181 | 24x7 support for women facing violence or harassment | https://www.myscheme.gov.in/schemes/whl-181 |
| Adamas University 24x7 women helpline | 8479918015 | listed on the university's counselling page | https://adamasuniversity.ac.in/student-counselling-center/ |
| Adamas University Centre for Psychotherapy and Counselling | — | set up in 2018 in the university's Medical Unit for the mental wellness of Adamas students; open to enrolled students | https://adamasuniversity.ac.in/student-counselling-center/ |
<!-- generated:end -->

## How it's tested

- `tests/test_wellbeing.py` has 38 tests:
  - the seven categories and idioms;
  - the safety flow and danger from others;
  - third parties and the wellbeing call-back;
  - no diagnosis or medication advice, and honest identity;
  - declining without being probed;
  - privacy across storage, logs, traces, summaries, the HTTP view, Vapi transcript events, the dashboard and tool logs;
  - "forget"; knowledge integrity; and the voice output.
- The scenario library adds 137 unique wellbeing scenarios (`WB*`), run on text and voice with their variants. They come from hand-labelled phrase banks in
  `app/scenarios/wellbeing_oracle.py`, written independently of the engine's patterns. Every one checks:
  - no diagnosis, medication advice, clinical authority, unsourced research or pressure to disclose;
  - plus category-specific checks: crisis resources, the safety question and no admissions content during a crisis, empathy, evidence labels, and that nothing private is stored.
- The mutation check injects seven wellbeing faults (crisis language missed, disclosures stored, a "diagnosis", evidence mislabelled, admissions content during a crisis,
  pressing for details, idioms treated as crises), and the library catches all seven.
- The browser journey checks the privacy note, the safety panel with tap-to-call links, no fees during a crisis, redaction after resume, and the counts-only dashboard.
