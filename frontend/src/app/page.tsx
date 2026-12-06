"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, human, when, type PublicConfig, type SessionView, type StudentRequestView, type Turn, type WellbeingState } from "@/lib/api";

type Line = { who: "me" | "tara" | "event"; text: string; private?: boolean };
type VapiLike = { stop: () => void; on: (e: string, cb: (...a: any[]) => void) => void };
const RESUME_KEY = "tara.continue";

const STARTERS = [
  "I want to do something in computers",
  "I'm in class 12 with PCM, 72%. Can I do B.Tech CSE?",
  "What are the B.Tech fees and scholarships for 2027?",
  "My daughter wants to join. Is the hostel safe for girls?",
  "I have a mechanical diploma with 68%. Can I join second year?",
  "I'd like to talk to someone from the admission team",
];

const PROFILE_LABELS: Record<string, string> = {
  name: "Name", user_type: "Speaking", qualification: "Qualification", stream: "Stream", subjects: "Subjects", marks_12: "Class 12",
  marks_ug: "Graduation", ug_degree: "Degree", gap_years: "Gap (years)", interests: "Interests", interest_focus: "Focus", career_goal: "Career goal",
  course_interest: "Programmes discussed", entrance: "Entrance", budget: "Budget", location: "Location", concerns: "Concerns",
};
const QUAL: Record<string, string> = { class12: "Class 12", graduate: "Graduate", diploma: "Diploma", postgraduate: "Postgraduate" };
const FACT_TYPE: Record<string, string> = {
  verified_institutional_fact: "Official", backend_calculated: "Calculated from official rules", next_action: "Next step",
  general_guidance: "General guidance", general_career_guidance: "General guidance",
};

function fmt(k: string, v: unknown): string {
  if (k === "qualification") return QUAL[String(v)] || String(v);
  if (k === "marks_12" || k === "marks_ug") return `${v}%`;
  if (k === "interest_focus") return String(v).split(":").pop()!.replace(/_/g, " ").replace(/\bai\b/, "AI");
  if (Array.isArray(v)) return v.join(", ");
  if (v && typeof v === "object") return Object.entries(v as Record<string, unknown>).map(([a, b]) => `${a.replace(/_/g, " ")} ${b}`).join(", ");
  return String(v);
}

function readResume(): string | null { try { return localStorage.getItem(RESUME_KEY); } catch { return null; } }
function writeResume(id: string | null) { try { if (id) localStorage.setItem(RESUME_KEY, id); else localStorage.removeItem(RESUME_KEY); } catch { /* storage unavailable */ } }

export default function Talk() {
  const [cfg, setCfg] = useState<PublicConfig | null>(null);
  const [sid, setSid] = useState<string | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [state, setState] = useState<SessionView | null>(null);
  const [last, setLast] = useState<Turn | null>(null);
  const [voice, setVoice] = useState<"off" | "connecting" | "live">("off");
  const [speaking, setSpeaking] = useState(false);
  const [level, setLevel] = useState(0);
  const [summary, setSummary] = useState<string | null>(null);
  const [resumable, setResumable] = useState<string | null>(null);
  const [request, setRequest] = useState<StudentRequestView | null>(null);
  const vapiRef = useRef<VapiLike | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<PublicConfig>("/api/public/config").then(setCfg).catch((e) => setErr((e as Error).message));
    setResumable(readResume());
  }, []);
  useEffect(() => { if (lines.length > 1) endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [lines]);

  const refresh = useCallback(async (id: string) => {
    try { setState(await api<SessionView>(`/api/sessions/${id}`)); } catch { /* polling is best-effort */ }
  }, []);

  useEffect(() => {
    if (voice !== "live" || !sid) return;
    const t = setInterval(() => refresh(sid), 2000);
    return () => clearInterval(t);
  }, [voice, sid, refresh]);

  // The student sees what has actually happened to their request, read back from the database.
  const ref = state?.assistance?.reference;
  useEffect(() => {
    if (!sid || !ref) { setRequest(null); return; }
    const load = () => api<StudentRequestView>(`/api/sessions/${sid}/assistance/${ref}`).then(setRequest).catch(() => setRequest(null));
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, [sid, ref]);

  async function begin(channel: "text" | "voice", resumeId?: string) {
    setSummary(null); setLast(null); setErr(null);
    const s = await api<SessionView & { greeting: string | null; resumed: boolean }>("/api/sessions", { json: { channel, resume_id: resumeId } });
    setSid(s.session_id); setState(s); writeResume(s.continue_code); setResumable(null);
    if (s.resumed) setLines(s.transcript.map((m) => ({ who: m.role === "user" ? "me" : "tara", text: m.text, private: m.private })));
    else setLines(s.greeting ? [{ who: "tara", text: s.greeting }] : []);
    return s.session_id;
  }

  async function send(msg: string) {
    const t = msg.trim();
    if (!t || busy) return;
    setBusy(true); setErr(null); setText("");
    try {
      const id = sid || (await begin("text"));
      setLines((l) => [...l, { who: "me", text: t }]);
      const r = await api<Turn & { state: SessionView }>(`/api/sessions/${id}/messages`, { json: { text: t } });
      setLines((l) => [...l, ...r.replies.map((x) => ({ who: "tara" as const, text: x.text }))]);
      setLast(r); setState(r.state);
    } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  }

  async function startVoice() {
    if (!cfg?.voice.available || !cfg.voice.public_key || !cfg.voice.assistant_id) return;
    setVoice("connecting"); setErr(null);
    try {
      const id = sid || (await begin("voice"));
      const { default: Vapi } = await import("@vapi-ai/web");
      const vapi = new Vapi(cfg.voice.public_key) as unknown as VapiLike & { start: (...a: unknown[]) => Promise<{ id?: string } | null> };
      vapiRef.current = vapi;
      vapi.on("call-start", () => setVoice("live"));
      vapi.on("call-end", async () => {
        setVoice("off"); setSpeaking(false); setLevel(0);
        const r = await api<{ summary: string }>(`/api/sessions/${id}/end`, { method: "POST" }).catch(() => null);
        if (r) setSummary(r.summary);
        refresh(id);
      });
      vapi.on("speech-start", () => setSpeaking(true));
      vapi.on("speech-end", () => setSpeaking(false));
      vapi.on("volume-level", (v: number) => setLevel(v));
      vapi.on("message", (m: { type?: string; role?: string; transcriptType?: string; transcript?: string }) => {
        if (m.type === "transcript" && m.transcriptType === "final" && m.transcript) {
          setLines((l) => [...l, { who: m.role === "user" ? "me" : "tara", text: m.transcript! }]);
        }
      });
      vapi.on("error", (e: unknown) => { setErr("The voice call stopped: " + JSON.stringify(e).slice(0, 160) + ". You can keep going by typing."); setVoice("off"); });
      // One assistant only. The session id lets the backend attach the call's tool calls to this conversation.
      const call = await vapi.start(cfg.voice.assistant_id, { variableValues: { session_id: id } });
      if (call?.id) await api(`/api/sessions/${id}/link-vapi`, { json: { vapi_call_id: call.id } });
    } catch (e) {
      setVoice("off");
      setErr(`Voice couldn't start (${(e as Error).message}). Allow microphone access, or type below: it's the same counsellor and the same information.`);
    }
  }

  async function endConversation() {
    if (voice === "live") { vapiRef.current?.stop(); return; }
    if (!sid) return;
    const r = await api<{ summary: string }>(`/api/sessions/${sid}/end`, { method: "POST" }).catch(() => null);
    if (r) setSummary(r.summary);
    refresh(sid);
  }

  function startOver() {
    writeResume(null); setResumable(null); setSid(null); setState(null); setLines([]); setLast(null); setSummary(null); setRequest(null);
  }

  const profile = Object.entries(state?.profile || last?.profile || {}).filter(([k, v]) => PROFILE_LABELS[k] && v !== null && v !== "" && !(Array.isArray(v) && !v.length) && !(k === "user_type" && v === "student"));
  const journey = state?.journey || last?.journey || null;
  const roadmap = state?.roadmap || null;
  const conflicts = state?.conflicts || [];
  const voiceReady = !!(cfg?.voice.available && cfg.voice.assistant_id);
  const wb: WellbeingState | undefined = last?.wellbeing || state?.wellbeing;
  const crisis = !!(wb && (wb.crisis || wb.risk === "high" || wb.risk === "imminent"));
  const privateTalk = !!(last?.wellbeing?.private || lines.some((l) => l.private));

  return (
    <div className="grid gap-8 pt-8 lg:grid-cols-[minmax(0,1fr)_340px]">
      <section aria-label="Conversation" className="min-w-0">
        <div className="max-w-2xl">
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">Talk to Tara about studying at Adamas.</h1>
          <p className="mt-3 text-slate">
            Tara is Adamas University&apos;s AI admission counsellor. She helps you find a programme, checks eligibility against the official rules,
            and works out 2027-28 fees and scholarships. If you&apos;d rather speak to a person, she&apos;ll record a request for the admission team.
          </p>
        </div>

        {resumable && !sid && (
          <div className="mt-6 flex flex-wrap items-center gap-3 rounded-2xl border border-marigold bg-marigold-soft p-4">
            <p className="min-w-0 flex-1 text-[15px]"><strong>You have an earlier conversation.</strong> Tara remembers what you told her.</p>
            <button onClick={() => begin("text", resumable).catch((e) => setErr((e as Error).message))} className="rounded-lg bg-ink px-4 py-2 font-bold text-white">Continue it</button>
            <button onClick={startOver} className="rounded-lg border border-ink-soft px-4 py-2 font-semibold">Start fresh</button>
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center gap-4 rounded-2xl border border-line bg-white p-5 shadow-sm">
          <button onClick={voice === "off" ? startVoice : endConversation} disabled={!voiceReady || voice === "connecting"}
            aria-label={voice === "live" ? "End voice call" : "Start voice call"}
            style={{ ["--v" as string]: speaking ? Math.max(level, 0.25) : level * 0.6 }}
            className={`ring-voice grid h-16 w-16 shrink-0 place-items-center rounded-full text-white disabled:cursor-not-allowed disabled:opacity-40 ${voice === "live" ? "bg-rose" : "bg-marigold"}`}>
            <MicIcon live={voice === "live"} />
          </button>
          <div className="min-w-0 flex-1 text-[15px]">
            {voice === "live" ? (
              <p><strong>{speaking ? "Tara is speaking" : "Listening…"}</strong> <span className="text-slate">Speak naturally. You can interrupt at any time.</span></p>
            ) : voice === "connecting" ? <p>Connecting the call…</p> : voiceReady ? (
              <p><strong>Talk by voice.</strong> <span className="text-slate">Your browser will ask to use the microphone.</span></p>
            ) : (
              <p className="text-slate">Voice isn&apos;t set up on this server yet. Typing below reaches the same counsellor with the same information.</p>
            )}
          </div>
        </div>

        <div className="mt-4 min-h-[340px] space-y-4 rounded-2xl border border-line bg-white p-5 shadow-sm sm:p-7" aria-live="polite">
          {lines.length === 0 && (
            <div>
              <p className="text-slate">Start with one of these, or ask in your own words:</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {STARTERS.map((s) => (
                  <button key={s} onClick={() => send(s)} className="rounded-lg border border-line px-3 py-2 text-left text-[15px] hover:border-ink-soft">{s}</button>
                ))}
              </div>
            </div>
          )}
          {lines.map((l, i) => <Bubble key={i} line={l} />)}
          {busy && <p className="text-sm text-slate">Tara is checking…</p>}
          <div ref={endRef} />
        </div>

        {err && <p role="alert" className="mt-3 rounded-lg bg-rose-soft px-4 py-3 text-rose">{err}</p>}
        {summary && (
          <div className="mt-3 rounded-lg border border-line bg-white px-4 py-3">
            <h2 className="text-lg font-bold">Conversation summary</h2>
            <p className="mt-1 text-[15px]">{summary}</p>
          </div>
        )}

        {crisis && <SafetyPanel />}

        <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="mt-4 flex gap-2 rounded-2xl border border-line bg-white p-2 shadow-sm">
          <label htmlFor="msg" className="sr-only">Your message</label>
          <input id="msg" value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} placeholder="Ask anything, e.g. 'Am I eligible for BBA with 64%?'"
            className="min-w-0 flex-1 rounded-lg border border-line bg-white px-4 py-3 text-[16px] outline-none focus:border-ink-soft" />
          <button disabled={busy || !text.trim()} className="rounded-lg bg-ink px-5 py-3 font-bold text-white disabled:opacity-40">Send</button>
          {sid && <button type="button" onClick={endConversation} className="rounded-lg border border-line bg-white px-4 py-3 text-ink-soft">End</button>}
        </form>
        {privateTalk && (
          <p className="mt-2 rounded-lg bg-teal-soft px-3 py-2 text-sm text-ink">
            What you share about how you&apos;re feeling isn&apos;t saved in your admissions record, and the admission team can&apos;t read it.
            Say &ldquo;forget what I told you&rdquo; to erase even the note that we talked about it.
          </p>
        )}
        {sid && <p className="mt-2 text-sm text-slate">This browser remembers the conversation so you can come back to it. <button onClick={startOver} className="underline">Forget it and start fresh</button></p>}
      </section>

      <aside className="space-y-6 lg:pt-2" aria-label="Your admission profile and progress">
        {ref && <RequestCard reference={ref} r={request} />}

        {journey && journey.progress > 0 && (
          <section>
            <h2 className="text-lg font-bold">Your progress</h2>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={journey.progress} aria-valuemin={0} aria-valuemax={100} aria-label="Admission journey progress">
              <div className="h-full rounded-full bg-teal" style={{ width: `${journey.progress}%` }} />
            </div>
            <ol className="mt-3 space-y-1 text-[15px]">
              {journey.stages.map((st) => (
                <li key={st.key} className={`flex items-center gap-2 ${st.done ? "" : st.key === journey.next ? "font-bold" : "text-slate"}`}>
                  <span aria-hidden="true" className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${st.done ? "bg-teal" : st.key === journey.next ? "bg-marigold" : "border-2 border-slate-300"}`} />
                  {st.label}{st.key === journey.next && <span className="sr-only"> (next)</span>}{st.done && <span className="sr-only"> (done)</span>}
                </li>
              ))}
            </ol>
          </section>
        )}

        {conflicts.length > 0 && (
          <section className="rounded-lg bg-marigold-soft p-4 text-[15px]">
            <h2 className="font-bold">Tara needs one detail confirmed</h2>
            {conflicts.map((c, i) => (
              <p key={i} className="mt-1">{PROFILE_LABELS[c.field] || human(c.field)}: {c.values.map((v) => `${fmt(c.field, v.value)} (${v.speaker})`).join(" or ")}. She won&apos;t check eligibility until it&apos;s settled.</p>
            ))}
          </section>
        )}

        <section>
          <h2 className="text-lg font-bold">What Tara knows about you</h2>
          {profile.length === 0 ? (
            <p className="mt-2 text-[15px] text-slate">Nothing yet. Details you share, like marks, subjects and interests, are remembered so you&apos;re never asked twice. You can correct them any time.</p>
          ) : (
            <dl className="mt-2 divide-y divide-line border-y border-line text-[15px]">
              {profile.map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4 py-1.5">
                  <dt className="text-slate">{PROFILE_LABELS[k]}</dt>
                  <dd className="text-right font-bold">{fmt(k, v)}</dd>
                </div>
              ))}
            </dl>
          )}
        </section>

        {roadmap && (
          <section>
            <h2 className="text-lg font-bold">Roadmap: {roadmap.course}</h2>
            <ol className="mt-2 space-y-2 border-l-2 border-teal pl-4 text-[15px]">
              {roadmap.steps.map((s, i) => (
                <li key={i}>
                  <span className="block text-sm text-slate">{s.phase} <span className="rounded bg-paper px-1.5">{FACT_TYPE[s.fact_type] || human(s.fact_type)}</span></span>
                  {s.action}
                </li>
              ))}
            </ol>
            <p className="mt-2 text-sm text-slate">{roadmap.note}</p>
          </section>
        )}

        <section>
          <h2 className="text-lg font-bold">How Tara answered</h2>
          {last?.wellbeing?.private ? (
            <p className="mt-2 text-[15px] text-slate">This was a private wellbeing conversation, so its details aren&apos;t shown or recorded. Tara used general, evidence-based guidance and never diagnoses.</p>
          ) : last ? (
            <ol className="mt-2 space-y-3 border-l-2 border-marigold pl-4 text-[15px]">
              {last.intents.some((x) => x !== "other") && <Step title="Understood as">{last.intents.filter((x) => x !== "other").map(human).join(", ")}</Step>}
              {last.trees.length > 0 && <Step title="Followed">{last.trees.map((x) => human(x.replace(/^[A-Z]_/, ""))).join(", ")}</Step>}
              <Step title="Checked with">{last.tools_used.length ? Array.from(new Set(last.tools_used)).map(human).join(", ") : "no lookup needed"}</Step>
              {last.result?.evidence_ids?.length > 0 && <Step title="Sources">{last.result.evidence_ids.length} official source{last.result.evidence_ids.length === 1 ? "" : "s"}</Step>}
              {last.escalation && (
                <Step title="Admission team">{last.escalation.should_offer ? "Offered, with your permission first" : "Not needed: Tara could answer this"}</Step>
              )}
            </ol>
          ) : <p className="mt-2 text-[15px] text-slate">After each answer you&apos;ll see how Tara read your question and what she checked.</p>}
        </section>
      </aside>
    </div>
  );
}

/** Shows only what has actually happened. Recorded, assigned and callback are separate facts. */
function RequestCard({ reference, r }: { reference: string; r: StudentRequestView | null }) {
  return (
    <section className="rounded-xl border-2 border-marigold bg-white p-4 text-[15px]">
      <h2 className="text-lg font-bold">Your request to the admission team</h2>
      <p className="mt-1">Reference <strong className="select-all tracking-wide">{reference}</strong></p>
      {r ? (
        <ul className="mt-2 space-y-1">
          <li>Recorded {when(r.created_at)}</li>
          <li>{r.status === "resolved" ? `Resolved ${when(r.resolved_at)}` : r.status === "closed" ? "Closed by the team" : r.status === "in_progress" ? "The team is working on it" : "Waiting in the team's queue"}</li>
          <li>{r.assigned_to ? "A team member has picked it up" : "Not picked up by anyone yet"}</li>
          <li>{r.callback_scheduled_at ? `Call booked for ${when(r.callback_scheduled_at)}` : `No call time booked yet${r.preferred_callback_time ? ` (you asked for ${r.preferred_callback_time})` : ""}`}</li>
          <li className="text-slate">They will call {r.phone}</li>
        </ul>
      ) : <p className="mt-1 text-slate">Checking the request…</p>}
      <p className="mt-2 text-sm text-slate">If it&apos;s urgent, call admissions on 1800 419 7423.</p>
    </section>
  );
}

/** Shown whenever there may be a risk to someone's safety. Numbers verified against government sources (Dec 2026). */
function SafetyPanel() {
  return (
    <section role="alert" aria-label="Get help now" className="mt-4 rounded-2xl border-2 border-rose bg-rose-soft p-5">
      <h2 className="text-xl font-bold text-ink">If you&apos;re in danger or might hurt yourself, get help now</h2>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <a href="tel:112" className="block rounded-xl bg-rose px-4 py-3 text-white">
          <span className="block font-display text-3xl font-bold">112</span>
          <span className="text-[15px]">Emergency: police, ambulance, fire</span>
        </a>
        <a href="tel:14416" className="block rounded-xl bg-white px-4 py-3 text-ink ring-2 ring-rose">
          <span className="block font-display text-3xl font-bold">14416</span>
          <span className="text-[15px]">Tele-MANAS: free, confidential mental-health support, 24 hours a day. Also 1-800-891-4416.</span>
        </a>
      </div>
      <p className="mt-3 text-[15px]">If someone you trust is nearby, tell them now and ask them to stay with you. Tara is an AI and can&apos;t send help.</p>
    </section>
  );
}

function Step({ title, children }: { title: string; children: React.ReactNode }) {
  return <li><span className="block text-sm text-slate">{title}</span><span className="font-bold">{children}</span></li>;
}

function Bubble({ line }: { line: Line }) {
  if (line.private && /not stored\]$/.test(line.text)) {
    return <p className={`text-sm italic text-slate ${line.who === "me" ? "text-right" : ""}`}>{line.who === "me" ? "Your private message (not stored)" : "Tara's reply to it (not stored)"}</p>;
  }
  if (line.who === "event") return <p className="border-y border-dashed border-marigold py-2 text-center text-sm text-ink-soft">{line.text}</p>;
  const me = line.who === "me";
  return (
    <div className={`flex ${me ? "justify-end" : "justify-start"}`}>
      <div className={`msg max-w-[85%] rounded-xl px-4 py-3 text-[16px] ${me ? "bg-ink text-white" : "bg-paper"}`}>
        {!me && <span className="mb-1 block text-sm font-bold text-ink-soft">Tara</span>}
        {line.text.split(/\n{2,}/).map((p, i) => <p key={i} className="whitespace-pre-line">{p}</p>)}
      </div>
    </div>
  );
}

function MicIcon({ live }: { live: boolean }) {
  return live ? (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" /></svg>
  ) : (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
    </svg>
  );
}
