"""Psychology knowledge Tara may explain, with the strength of evidence behind each item.

Rules for this file:
- Every item states its evidence level. "established" means strong, consistent evidence or professional consensus;
  "promising" means good but limited evidence; "mixed" means findings conflict or effects are small; "guidance" means
  practical general guidance, not a specific research finding.
- References are real, citable works or official pages. Several were checked online on 2026-12-05 (marked verified=True);
  the rest are standard, widely cited works. Tara never cites anything that is not in an item's refs.
- No statistics appear unless they are in the cited source (the habit item quotes Lally et al., 2010).
- Nothing here is diagnostic. Items about conditions explain what they are and when to see a qualified professional.
"""

from __future__ import annotations

from typing import Any

LAST_REVIEWED = "2026-12-05"

EVIDENCE_LABEL = {
    "established": "This is well established in psychology research.",
    "promising": "There's encouraging but still limited evidence for this.",
    "mixed": "The evidence here is mixed, so treat it with some caution.",
    "guidance": "This is general guidance rather than a specific research finding.",
}

# Resources (verified 2026-12-05 against government / university pages).
RESOURCES = {
    "emergency": {"name": "Emergency (police, ambulance, fire)", "number": "112", "note": "India's single emergency number (ERSS)",
                  "source": "https://www.ncw.gov.in/other-useful-helplines/"},
    "telemanas": {"name": "Tele-MANAS", "number": "14416", "alt": "1-800-891-4416",
                  "note": "free, confidential, 24x7 national mental-health helpline (Ministry of Health and Family Welfare), in about 20 languages",
                  "source": "https://pib.gov.in/PressReleasePage.aspx?PRID=2022057"},
    "child": {"name": "Childline", "number": "1098", "note": "24x7 helpline for children (under 18) who need care or protection",
              "source": "https://www.ncw.gov.in/other-useful-helplines/"},
    "women": {"name": "Women Helpline", "number": "181", "note": "24x7 support for women facing violence or harassment",
              "source": "https://www.myscheme.gov.in/schemes/whl-181"},
    "adamas_women": {"name": "Adamas University 24x7 women helpline", "number": "8479918015", "note": "listed on the university's counselling page",
                     "source": "https://adamasuniversity.ac.in/student-counselling-center/"},
    "adamas_counselling": {"name": "Adamas University Centre for Psychotherapy and Counselling",
                           "note": "set up in 2018 in the university's Medical Unit for the mental wellness of Adamas students; open to enrolled students",
                           "source": "https://adamasuniversity.ac.in/student-counselling-center/"},
}

KB: list[dict[str, Any]] = [
    {"id": "stress", "kind": "general", "match": r"\bstress\b(?! (management|about|over))|what is stress|why do (we|people) (get|feel) stress",
     "title": "Stress",
     "explain": "Stress is how your body and mind respond to demands that feel challenging. In short bursts it can sharpen focus. When it is intense "
                "or goes on for a long time without recovery, it tends to affect sleep, mood, concentration and health. Stress on its own is not an illness.",
     "evidence": "established",
     "tips": ["Break the demand into smaller, concrete steps.", "Protect your sleep and take short breaks.",
              "Move your body — even a walk helps.", "Talk to someone you trust."],
     "refs": ["American Psychological Association, stress topic pages", "World Health Organization, physical activity guidelines (2020)"]},
    {"id": "anxiety", "kind": "general", "match": r"difference between stress and (clinical )?anxiety( disorder)?|stress (vs|versus|or) (clinical )?anxiety( disorder)?|clinical anxiety|anxiety disorders?|what is anxiety|anxiety (vs|versus|or) (normal|worry|stress)|difference between (stress|worry) and anxiety|is anxiety (normal|bad)|anxiety disorder",
     "title": "Anxiety",
     "explain": "Anxiety is a normal feeling of worry or fear, and in small amounts it helps you prepare. It becomes worth checking with a qualified "
                "professional when it is very intense, lasts a long time, feels out of proportion to the situation, or gets in the way of daily life. "
                "Only a qualified professional can assess whether it is an anxiety disorder.",
     "evidence": "established",
     "tips": ["Slow your breathing: breathe out for longer than you breathe in.", "Name the worry and the next small step you can take.",
              "Cut down on caffeine if you feel jittery."],
     "refs": ["World Health Organization, Anxiety disorders fact sheet (2023)"]},
    {"id": "exam_anxiety", "kind": "academic", "match": r"exam (anxiety|stress|fear|nerves|pressure|phobia)|(nervous|anxious|scared|afraid|panic\w*) (about|before|for|of) (my |the |an? )?(exams?|tests?|boards?|results?|jee|neet|entrance)|test anxiety|blank (out )?in (the )?exam|mind goes blank",
     "title": "Exam anxiety",
     "explain": "Feeling nervous before exams is very common, and some nervousness can help you focus. Too much can make it harder to recall what you know. "
                "Things that help: preparing with practice questions so recall feels familiar, slow breathing to calm the body, and reading your racing "
                "heart as your body getting ready rather than as a sign you'll fail.",
     "evidence": "promising",
     "tips": ["Do timed practice papers so the exam feels familiar.", "Before you start, take a few slow breaths with a long exhale.",
              "Tell yourself 'this energy is my body getting ready'.", "Sleep the night before instead of cramming."],
     "refs": ["Jamieson et al. (2010), Journal of Experimental Social Psychology — reappraising arousal", "Dunlosky et al. (2013), Psychological Science in the Public Interest"]},
    {"id": "procrastination", "kind": "academic", "match": r"procrastinat\w*|keep putting (it|things|studying) off|can'?t (start|get started)|lazy",
     "title": "Procrastination",
     "explain": "Procrastination is usually less about laziness and more about avoiding the unpleasant feelings a task brings up — boredom, worry, "
                "self-doubt. Putting it off gives short-term relief but costs your future self. Being kind to yourself after a slip tends to help "
                "more than harsh self-criticism.",
     "evidence": "established",
     "tips": ["Make the first step tiny: 'open the book and do one question'.", "Work in a short timed block, then take a break.",
              "Keep your phone in another room while you start.", "If you slip, forgive yourself and restart — don't pile on guilt."],
     "refs": ["Sirois & Pychyl (2013), Social and Personality Psychology Compass", "Wohl, Pychyl & Bennett (2010), Personality and Individual Differences"]},
    {"id": "study_techniques", "kind": "academic", "match": r"how (to|do i|can i|should i) (study|learn|revise|remember|memori[sz]e)|study (techniques?|methods?|tips|better|effectively|smart)|best way to (study|learn|revise|remember)|retain what i (study|read)|forget what i (study|studied|read)",
     "title": "Effective study techniques",
     "explain": "Two techniques have the strongest evidence: testing yourself (practice questions, flashcards, recalling from memory) and spreading study "
                "over several sessions instead of cramming. Rereading and highlighting feel productive but help much less.",
     "evidence": "established",
     "tips": ["After reading a topic, close the book and write what you remember.", "Revisit each topic after a day, then after a few days.",
              "Use past papers as practice, not just for checking.", "Mix related topics in one session once you know the basics."],
     "refs": ["Dunlosky et al. (2013), Psychological Science in the Public Interest"]},
    {"id": "learning_styles", "kind": "academic", "match": r"learning style|visual learner|auditory learner|kina?esthetic|vak|am i a (visual|auditory)|how do i learn best|what kind of learner",
     "title": "Learning styles",
     "explain": "Many people believe they learn best as a 'visual', 'auditory' or 'hands-on' learner, and people do have preferences. But careful studies "
                "have not found that matching teaching to a person's preferred style improves learning. It works better to match the method to the "
                "material — diagrams for structures, practice for skills — and to test yourself.",
     "evidence": "established",
     "tips": ["Use the format that fits the content, not a fixed 'style'.", "Combine words with pictures where it helps.", "Test yourself on everything."],
     "refs": ["Pashler, McDaniel, Rohrer & Bjork (2008), Psychological Science in the Public Interest"]},
    {"id": "motivation", "kind": "general", "match": r"motivat\w*|no (drive|energy) to (study|work)|stay (focused|motivated)|why (can'?t|don'?t) i (feel like|want to) (study|work)",
     "title": "Motivation",
     "explain": "Motivation tends to be stronger and last longer when you feel some choice in what you do, feel able to do it, and feel connected to people "
                "around you. Motivation often follows action: starting small can build it.",
     "evidence": "established",
     "tips": ["Connect the task to something you care about.", "Set a goal small enough that you're confident you'll do it.",
              "Study with a friend or tell someone your plan."],
     "refs": ["Ryan & Deci (2000), American Psychologist — self-determination theory"]},
    {"id": "confidence", "kind": "general", "match": r"confidence|self[- ]?(belief|doubt|esteem|efficacy)|believe in myself|not (good|smart|clever) enough|i'?m (bad|useless) at",
     "title": "Confidence",
     "explain": "Confidence about a particular task — what psychologists call self-efficacy — grows mostly through experiences of succeeding at "
                "manageable steps. It also grows from seeing people like you succeed and from encouragement. It is specific: you can be unsure "
                "about maths and confident about writing.",
     "evidence": "established",
     "tips": ["Pick a small, achievable target and finish it.", "Keep a list of things you've managed.", "Learn from someone a step ahead of you."],
     "refs": ["Bandura (1977), Psychological Review — self-efficacy"]},
    {"id": "habits", "kind": "general", "match": r"habits?|routine|how long (does it take )?to (form|build|make) a habit|be consistent|consistency",
     "title": "Habits",
     "explain": "Habits form when you repeat an action in the same situation until it starts to feel automatic. It usually takes longer than people expect: "
                "in one study it took a median of about 66 days, with a very wide range between people. Missing an occasional day did not ruin progress.",
     "evidence": "promising",
     "tips": ["Tie the new habit to a fixed cue, like after breakfast.", "Start with a tiny version you can't fail.", "If you miss a day, just restart the next."],
     "refs": ["Lally, van Jaarsveld, Potts & Wardle (2010), European Journal of Social Psychology"]},
    {"id": "sleep", "kind": "academic", "match": r"\bsleep\b|all[- ]nighter|stay(ing)? up (all night|late) (to )?(study|before)|study at night",
     "title": "Sleep and learning",
     "explain": "Sleep helps the brain consolidate what you learned during the day. Cutting sleep to study, especially the night before an exam, tends "
                "to hurt recall and concentration.",
     "evidence": "established",
     "tips": ["Keep a regular sleep time in exam season.", "Revise earlier in the day and sleep on it.", "Avoid screens in the last half hour before bed."],
     "refs": ["Walker & Stickgold (2006), Annual Review of Psychology"]},
    {"id": "growth_mindset", "kind": "general", "match": r"growth mind ?set|fixed mind ?set|mind ?set",
     "title": "Growth mindset",
     "explain": "A growth mindset is the belief that abilities can develop with effort and good strategies. Large reviews found only weak links between "
                "mindset and grades on average, and mindset programmes had small effects, though some students who are struggling may benefit more.",
     "evidence": "mixed",
     "tips": ["Focus on strategies, not just effort: if one approach fails, try another.", "Treat mistakes as information about what to practise next."],
     "refs": ["Sisk et al. (2018), Psychological Science"]},
    {"id": "impostor", "kind": "career", "match": r"imp(o|a)st(e|o)r|feel like a fraud|don'?t deserve|everyone (else )?is (smarter|better)|i don'?t belong",
     "title": "Impostor feelings",
     "explain": "Impostor feelings — believing you're not as capable as others think, despite evidence — are commonly reported, especially at moments of "
                "transition like starting college. It is a description of an experience, not a diagnosis.",
     "evidence": "established",
     "tips": ["Write down the evidence of what you've actually done.", "Remember others often feel the same and don't show it.",
              "Talk about it with a mentor or friend."],
     "refs": ["Clance & Imes (1978), Psychotherapy: Theory, Research & Practice"]},
    {"id": "perfectionism", "kind": "general", "match": r"perfectionis\w*|has to be perfect|fear of (making )?mistakes|scared of failing|fear of failure",
     "title": "Perfectionism and fear of failure",
     "explain": "High standards can be helpful. The harmful part is usually harsh self-criticism and fear of any mistake, which research links with stress "
                "and procrastination.",
     "evidence": "promising",
     "tips": ["Decide what 'good enough' looks like before you start.", "Treat a mistake as one data point, not a verdict on you."],
     "refs": ["Stoeber & Otto (2006), Personality and Social Psychology Review"]},
    {"id": "comparison", "kind": "career", "match": r"compare myself with others|compar\w* (myself|me) (to|with)|everyone (else )?(is ahead|has it figured|knows what)|my friends (are|have) (all )?(got|getting|doing)|social media (makes|is making) me",
     "title": "Comparing yourself with others",
     "explain": "Comparing ourselves with others is a basic human tendency. Comparing with people who seem ahead can motivate, but often leaves people "
                "feeling worse, partly because we compare our inside with others' outside. How much social media itself affects wellbeing is still debated.",
     "evidence": "mixed",
     "tips": ["Compare with your own progress from last month.", "Notice when scrolling leaves you feeling worse and take a break."],
     "refs": ["Festinger (1954), Human Relations — social comparison theory"]},
    {"id": "decision_making", "kind": "career", "match": r"(make|making|take|taking) (a |the )?(big |hard |difficult |important |right )?decision|wrong (choice|decision|course|stream)|choose the wrong|fear of choosing|can'?t decide|indecisive|overthink\w*|too many (options|choices)|analysis paralysis|how (do|should) i (choose|decide)",
     "title": "Making a big decision",
     "explain": "Big decisions feel hard when there are many options and the future is uncertain. It usually helps to write down what matters most to you, "
                "compare a few options on the same points, get real facts instead of guesses, and notice which choices are easy to change later.",
     "evidence": "guidance",
     "tips": ["List your top three priorities.", "Compare two or three options side by side.", "Ask 'how reversible is this?'"],
     "refs": ["Scheibehenne, Greifeneder & Todd (2010), Journal of Consumer Research — evidence on 'choice overload' is mixed"]},
    {"id": "burnout", "kind": "general", "match": r"burn(ed|t)? ?out|burnout",
     "title": "Burnout",
     "explain": "The World Health Organization describes burn-out as a result of chronic workplace stress that hasn't been managed. It is classed as an "
                "occupational phenomenon, not a medical condition, and involves exhaustion, distance from the work and feeling less effective. Students "
                "describe similar exhaustion from long periods of study pressure without rest.",
     "evidence": "established",
     "tips": ["Build real rest into your week.", "Reduce what you can, and ask for help with the rest.",
              "If exhaustion lasts or affects daily life, see a doctor or counsellor."],
     "refs": ["World Health Organization (2019), Burn-out an 'occupational phenomenon': ICD-11"]},
    {"id": "emotions", "kind": "general", "match": r"(manage|control|deal with|handle|regulate) (my )?(emotions|feelings|anger)|emotional regulation|why do i feel (so )?(emotional|everything)",
     "title": "Managing emotions",
     "explain": "Emotions carry useful information, and they rise and fall. Simply putting a feeling into words — 'I'm anxious about the result' — can take "
                "some of the edge off it.",
     "evidence": "promising",
     "tips": ["Name the feeling as precisely as you can.", "Pause and breathe before reacting.", "Ask what the feeling is telling you you need."],
     "refs": ["Lieberman et al. (2007), Psychological Science — affect labelling"]},
    {"id": "exercise", "kind": "general", "match": r"exercise|physical activity|walk(ing)? (helps|for mood)|does (exercise|sport) help",
     "title": "Physical activity and mood",
     "explain": "Regular physical activity is linked with fewer symptoms of anxiety and depression and with better sleep and thinking.",
     "evidence": "established",
     "tips": ["Aim for movement most days, even short walks.", "Pick something you enjoy so it lasts."],
     "refs": ["World Health Organization (2020), Guidelines on physical activity and sedentary behaviour"]},
    {"id": "personality", "kind": "career", "match": r"personality (test|type)|mbti|myers[- ]briggs|introvert|extrovert|big five",
     "title": "Personality and personality tests",
     "explain": "The best-supported model in research describes personality on five broad dimensions (the 'Big Five'). Popular type tests such as the MBTI "
                "are enjoyable for reflection but have been criticised for limited reliability, so they shouldn't decide your career.",
     "evidence": "established",
     "tips": ["Use personality ideas for reflection, not as a verdict.", "Try real tasks from a field to see how they suit you."],
     "refs": ["Pittenger (2005), Consulting Psychology Journal: Practice and Research"]},
    {"id": "interests", "kind": "career", "match": r"riasec|holland code|career (interest|aptitude) test|which career suits (me|my personality)",
     "title": "Career interests",
     "explain": "Career guidance often uses Holland's six interest areas: practical, investigative, artistic, social, enterprising and organising. "
                "Interests are one input, alongside abilities, values and opportunities, and they develop as you try new things.",
     "evidence": "established",
     "tips": ["Notice which activities make you lose track of time.", "Try short projects or courses before committing."],
     "refs": ["Holland (1997), Making Vocational Choices"]},
    {"id": "homesickness", "kind": "general", "match": r"homesick\w*|miss(ing)? (my )?(home|family|parents)|lonely|loneliness|no friends|living away from home|hostel life (alone|lonely)",
     "title": "Homesickness and loneliness",
     "explain": "Missing home and feeling lonely are common when starting college, and they usually ease as routines and friendships form.",
     "evidence": "guidance",
     "tips": ["Join a club or activity in the first weeks.", "Keep a regular call time with family.", "Say yes to small invitations."],
     "refs": []},
    {"id": "focus", "kind": "academic", "match": r"(can'?t|cannot|unable to|how to|how can i|trouble|difficulty) (focus|concentrat\w*)|distract\w*|phone (addiction|while studying)|multitask\w*",
     "title": "Focus and distraction",
     "explain": "Switching between tasks has a real cost in time and accuracy, so checking your phone while studying slows learning. Short, single-task "
                "study blocks with planned breaks tend to work better.",
     "evidence": "established",
     "tips": ["Put your phone in another room during a study block.", "Work for a set time, then take a short break.", "Write down distracting thoughts to deal with later."],
     "refs": ["Monsell (2003), Trends in Cognitive Sciences — task switching"]},
    {"id": "cognitive_dissonance", "kind": "general", "match": r"cognitive dissonance|dissonance|(believe|value) one thing (but|and) do (another|the opposite)|justify(ing)? (a |my )?(bad )?(choice|decision)|convince myself (it was|i made) the right",
     "title": "Cognitive dissonance",
     "explain": "Cognitive dissonance is the discomfort people feel when their actions and beliefs don't match — for example, believing studies matter "
                "while not studying. People tend to reduce it by changing the behaviour, changing the belief, or explaining the gap away. In decisions, "
                "it can make us defend a choice we've already made (say, a course) more strongly than the evidence supports.",
     "evidence": "established",
     "tips": ["Notice when you're defending a choice rather than checking it.", "Write down the evidence for and against before deciding.",
              "Changing your mind on new information is a strength, not a failure."],
     "refs": ["Festinger (1957), A Theory of Cognitive Dissonance", "Harmon-Jones & Mills (eds., 2019), Cognitive Dissonance, 2nd ed., APA"]},
    {"id": "classical_conditioning", "kind": "general", "match": r"classical conditioning|pavlov\w*|conditioned (response|stimulus|reflex)",
     "title": "Classical conditioning",
     "explain": "Classical conditioning is learning by association: a neutral signal that repeatedly comes just before something meaningful starts to "
                "trigger a response on its own. Pavlov showed dogs salivating to a sound that had been paired with food. In everyday life it helps explain "
                "why an exam hall or a particular subject can come to feel stressful after bad experiences — and why calm, repeated positive "
                "experiences can weaken that link.",
     "evidence": "established",
     "tips": ["Study in a consistent, calm place so the place becomes linked with focus.", "Practise under exam-like conditions that go well, to build calmer associations."],
     "refs": ["Pavlov (1927), Conditioned Reflexes", "Rescorla (1988), American Psychologist — Pavlovian conditioning: it's not what you think it is"]},
    {"id": "operant_conditioning", "kind": "general", "match": r"operant conditioning|skinner|reinforcement|positive reinforcement|negative reinforcement|punishment (vs|versus|and) reinforcement|reward (system|chart)",
     "title": "Operant conditioning",
     "explain": "Operant conditioning is learning from consequences: behaviour followed by something rewarding becomes more likely, and behaviour followed "
                "by something unpleasant becomes less likely. 'Negative reinforcement' means removing something unpleasant (which also strengthens a "
                "behaviour) — it is not the same as punishment. Rewards work best when they come soon after the behaviour.",
     "evidence": "established",
     "tips": ["Give yourself a small reward right after a study block, not at the end of the week.", "Make the first step easier rather than relying on punishment."],
     "refs": ["Skinner (1938), The Behavior of Organisms", "Thorndike (1898) — the law of effect"]},
    {"id": "memory", "kind": "academic", "match": r"why do i (keep )?forget(ting)? (what i (study|studied|read|learn\w*)|everything i (study|studied|read))|what is the forgetting curve|(improve|better|boost) (my )?memory|memory (for|in) (exams?|studies)|how (does|do) (memory|we remember) work|^what is memory|forget(ting)? (curve|what i (study|studied|read|learn))|forgetting curve|ebbinghaus|how (does|do) (memory|we remember)|working memory|short[- ]term memory|long[- ]term memory|remember (more|better)",
     "title": "Memory and forgetting",
     "explain": "We forget quickly after first learning something, and much of the loss happens in the first day or two (Ebbinghaus's forgetting curve). "
                "Reviewing at spaced intervals and testing yourself — trying to recall without looking — slow that forgetting far more than rereading. "
                "Working memory, which holds what you're thinking about right now, is small, so breaking material into chunks helps.",
     "evidence": "established",
     "tips": ["Review new material the next day, then a few days later, then a week later.", "Close the book and write down what you remember, then check.",
              "Learn in chunks and connect new ideas to what you already know."],
     "refs": ["Ebbinghaus (1885), Memory", "Roediger & Karpicke (2006), Psychological Science — test-enhanced learning", "Cowan (2001), Behavioral and Brain Sciences — working-memory capacity"]},
    {"id": "attention", "kind": "academic", "match": r"\battention\b(?! (to|please))|attention span|selective attention|why (can'?t|do) i (lose|pay) attention|mind wander\w*",
     "title": "Attention",
     "explain": "Attention is limited: we can only focus fully on one demanding task at a time, so attention is a resource you choose where to spend. Minds "
                "naturally wander, especially during long passive tasks like rereading; active work such as answering questions holds attention better. "
                "The popular claim that attention spans have shrunk to a few seconds isn't supported by good evidence.",
     "evidence": "established",
     "tips": ["Turn reading into a task: write a question first, then read to answer it.", "Take a short break when you notice your mind wandering repeatedly."],
     "refs": ["Kahneman (1973), Attention and Effort", "Smallwood & Schooler (2015), Annual Review of Psychology — mind-wandering"]},
    {"id": "resilience", "kind": "general", "match": r"resilien\w*|bounce back|cope with (failure|rejection|setbacks?)|after (failing|failure)",
     "title": "Resilience",
     "explain": "Resilience is the process of adapting well when things go wrong. It isn't a fixed trait: supportive relationships, looking after your health, "
                "and seeing setbacks as something you can learn from all help it grow.",
     "evidence": "guidance",
     "tips": ["Lean on people you trust.", "Look after sleep, food and movement.", "Ask 'what can I learn from this?' once the sting fades."],
     "refs": ["American Psychological Association, 'Building your resilience'"]},
    {"id": "depression_info", "kind": "general", "match": r"what is depression|signs of depression|depression (symptoms|meaning)|difference between sadness and depression|is depression (real|treatable)",
     "title": "Depression",
     "explain": "Depression is more than ordinary sadness. Health organisations describe it as low mood or loss of interest for most of the day, nearly every "
                "day, for at least two weeks, often with changes in sleep, appetite, energy or concentration. It is common and treatable, and only a "
                "qualified professional can diagnose it.",
     "evidence": "established",
     "tips": ["If this sounds like you or someone close, talk to a doctor or counsellor.", "Tele-MANAS (14416) is free and confidential."],
     "refs": ["World Health Organization, Depressive disorder (depression) fact sheet (2023)"]},
    {"id": "asking_about_suicide", "kind": "general", "match": r"(does|will) (talking|asking) about suicide|put the idea in (their|his|her) head|should i ask (my friend|them|him|her) (if|about)",
     "title": "Talking about suicide",
     "explain": "Research reviews have found no evidence that asking someone directly about suicidal thoughts increases those thoughts; it can open the door to "
                "getting help.",
     "evidence": "established",
     "tips": ["Ask directly and calmly, and listen.", "Don't promise to keep it secret if they're in danger.", "Help them contact Tele-MANAS (14416) or 112."],
     "refs": ["Dazzi, Gribble, Wessely & Fear (2014), Psychological Medicine"]},
    {"id": "parent_communication", "kind": "parent", "match": r"talk to my (parents?|father|mother|dad|mom|mum)|convince my (parents?|father|mother|dad|mom|mum)|my (son|daughter|child) (won'?t|doesn'?t) (listen|talk|agree)|how (do|can|should) i talk to my (son|daughter|child)",
     "title": "Talking about choices as a family",
     "explain": "Family talks about courses go better when both sides explain their reasons and their worries, and when the shared goal — a secure, "
                "satisfying future — is separated from the particular route. Looking at the same facts together, such as fees, eligibility and "
                "career paths, helps the conversation stay practical.",
     "evidence": "guidance",
     "tips": ["Pick a calm time, not right after an argument.", "Each person says what they want and why, without interruption.",
              "Compare two options on the same points.", "Agree on one next step, like visiting or speaking to the admission team together."],
     "refs": []},
]

KB_BY_ID = {x["id"]: x for x in KB}
