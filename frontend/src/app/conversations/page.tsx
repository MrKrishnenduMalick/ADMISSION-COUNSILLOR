"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { StaffGate } from "@/components/StaffGate";
import { api, human, when, type AssistanceRequest } from "@/lib/api";

type Row = {
  id: string; channel: string; status: string; turns: number; started_at: string; name: string | null; courses: string[];
  summary: string | null; outcome: string | null; journey_progress: number | null; next_stage: string | null; assistance_refs: string[] | null;
};
type Detail = {
  id: string; channel: string; status: string; started_at: string; ended_at: string | null; journey_stage: string | null; journey_progress: number | null;
  transcript: { role: string; agent: string | null; text: string }[]; profile: Record<string, unknown>;
  summaries: { summary: string; outcome: string }[]; assistance_requests: AssistanceRequest[];
  decision_traces: { turn: number; intent: string; trees: string[]; tools: string[]; status: string; next_question: string | null; evidence_ids: string[] }[];
  tool_logs: { tool: string; ok: boolean; ms: number }[];
};

export default function Page() {
  return <StaffGate>{() => <Suspense fallback={<p className="mt-8 text-slate">Loading…</p>}><Conversations /></Suspense>}</StaffGate>;
}

function Conversations() {
  const params = useSearchParams();
  const router = useRouter();
  const id = params.get("id");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [d, setD] = useState<Detail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [showTrace, setShowTrace] = useState(false);
  const [search, setSearch] = useState("");
  const [channel, setChannel] = useState("");
  const [term, setTerm] = useState("");
  useEffect(() => { const t = setTimeout(() => setTerm(search.trim()), 300); return () => clearTimeout(t); }, [search]);

  useEffect(() => {
    const p = new URLSearchParams();
    if (term) p.set("q", term);
    if (channel) p.set("channel", channel);
    api<Row[]>(`/api/dashboard/conversations${p.size ? "?" + p.toString() : ""}`, { staff: true }).then((r) => { setRows(r); setErr(null); }).catch((e) => setErr((e as Error).message));
  }, [term, channel]);
  useEffect(() => { setD(null); if (id) api<Detail>(`/api/dashboard/conversations/${id}`, { staff: true }).then(setD).catch((e) => setErr((e as Error).message)); }, [id]);

  return (
    <div className="grid gap-8 pt-8 lg:grid-cols-[380px_minmax(0,1fr)]">
      <section className={id ? "hidden lg:block" : ""}>
        <h1 className="text-3xl font-bold">Conversations</h1>
        <div className="mt-3 flex gap-2">
          <label className="grow"><span className="sr-only">Search conversations</span>
            <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name, programme, summary or reference"
              className="w-full rounded-lg border border-line bg-white px-3 py-2 text-[15px] outline-none focus:border-ink-soft" /></label>
          <label><span className="sr-only">Channel</span>
            <select value={channel} onChange={(e) => setChannel(e.target.value)} className="rounded-lg border border-line bg-white px-2 py-2 text-[15px]">
              <option value="">All</option><option value="text">Text</option><option value="voice">Voice</option>
            </select></label>
        </div>
        {err && <p role="alert" className="mt-3 rounded-lg bg-rose-soft px-3 py-2 text-rose">{err}</p>}
        {rows && rows.length === 0 && <p className="mt-3 text-slate">{term || channel ? "No conversations match these filters." : "No conversations yet."}</p>}
        <ul className="mt-4 divide-y divide-line overflow-hidden rounded-xl border border-line bg-white">
          {rows?.map((r) => (
            <li key={r.id}>
              <button onClick={() => router.push(`/conversations?id=${r.id}`)} aria-current={r.id === id ? "true" : undefined}
                className={`w-full px-4 py-3 text-left ${r.id === id ? "bg-marigold-soft" : "hover:bg-paper"}`}>
                <div className="flex items-baseline justify-between gap-2">
                  <strong>{r.name || "Anonymous"}</strong>
                  <span className="text-sm text-slate">{when(r.started_at)}</span>
                </div>
                <p className="text-sm text-slate">
                  {r.channel === "voice" ? "Voice" : "Text"}, {r.turns} messages{r.journey_progress != null ? `, ${r.journey_progress}% through` : ""}
                  {r.assistance_refs?.length ? ", asked for the team" : ""}
                </p>
                {r.courses.length > 0 && <p className="truncate text-sm">{r.courses.join(", ")}</p>}
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section aria-label="Conversation detail" className="min-w-0">
        {!id && <p className="mt-14 hidden text-slate lg:block">Choose a conversation to read its transcript, what Tara learned about the student, and how she reached each answer.</p>}
        {id && !d && !err && <p className="mt-14 text-slate">Loading…</p>}
        {d && (
          <div className="space-y-6">
            <button onClick={() => router.push("/conversations")} className="text-sm font-semibold text-ink-soft underline lg:hidden">Back to the list</button>
            <div>
              <h2 className="text-2xl font-bold">{String(d.profile?.name || "Anonymous student")}</h2>
              <p className="text-slate">{d.channel === "voice" ? "Voice" : "Text"} conversation, started {when(d.started_at)}{d.ended_at ? `, ended ${when(d.ended_at)}` : ", still open"}</p>
            </div>
            {d.assistance_requests.map((r) => (
              <Link key={r.reference} href={`/requests?status=all&ref=${r.reference}`} className="block rounded-xl bg-marigold-soft p-4 hover:ring-2 hover:ring-marigold">
                <strong>Asked for the admission team: {r.reference}</strong>
                <span className="block text-[15px]">{r.reason}. Status {human(r.status)}{r.assigned_to ? `, with ${r.assigned_to}` : ", unassigned"}.</span>
              </Link>
            ))}
            {d.summaries.map((sm, i) => (
              <div key={i} className="rounded-xl border border-line bg-white p-4">
                <h3 className="font-bold">Summary</h3>
                <p className="mt-1">{sm.summary}</p>
              </div>
            ))}
            <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_280px]">
              <div>
                <div className="flex items-baseline justify-between">
                  <h3 className="font-bold">{showTrace ? "How Tara decided, turn by turn" : "Transcript"}</h3>
                  <button onClick={() => setShowTrace(!showTrace)} className="text-sm font-semibold underline">{showTrace ? "Show transcript" : "Show decision trail"}</button>
                </div>
                {showTrace ? (
                  <ol className="mt-2 space-y-2 text-[15px]">
                    {d.decision_traces.map((t, i) => (
                      <li key={i} className="rounded-lg bg-white px-4 py-2.5">
                        <span className="block text-sm text-slate">Turn {t.turn}: {human(t.intent)}, {human(t.status)}</span>
                        {t.trees?.length > 0 && <span className="block">Followed {t.trees.map((x) => human(x.replace(/^[A-Z]_/, ""))).join(", ")}</span>}
                        {t.tools?.length > 0 && <span className="block text-sm">Tools: {Array.from(new Set(t.tools)).join(", ")}</span>}
                        {t.evidence_ids?.length > 0 && <span className="block text-sm text-slate">Sources: {t.evidence_ids.join(", ")}</span>}
                        {t.next_question && <span className="block text-sm">Asked next: {t.next_question}</span>}
                      </li>
                    ))}
                  </ol>
                ) : (
                  <ol className="mt-2 space-y-3">
                    {d.transcript.map((m, i) => (
                      <li key={i} className={`rounded-lg px-4 py-2.5 text-[15px] ${m.role === "user" ? "bg-ink text-white" : "bg-white"}`}>
                        <span className={`block text-sm font-bold ${m.role === "user" ? "text-marigold-soft" : "text-ink-soft"}`}>{m.role === "user" ? "Student" : "Tara"}</span>
                        <span className="whitespace-pre-line">{m.text}</span>
                      </li>
                    ))}
                  </ol>
                )}
              </div>
              <div className="space-y-6">
                <div>
                  <h3 className="font-bold">Student details</h3>
                  <dl className="mt-2 divide-y divide-line border-y border-line text-sm">
                    {Object.entries(d.profile || {}).filter(([, v]) => v !== null && v !== "" && v !== "neutral" && !(Array.isArray(v) && !v.length)).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-3 py-1"><dt className="text-slate">{human(k)}</dt><dd className="text-right font-bold">{Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : String(v)}</dd></div>
                    ))}
                  </dl>
                </div>
                <div>
                  <h3 className="font-bold">Backend tools used ({d.tool_logs.length})</h3>
                  <ul className="mt-2 space-y-1 text-sm text-slate">
                    {d.tool_logs.map((t, i) => <li key={i} className="flex justify-between gap-2"><span className={t.ok ? "" : "text-rose"}>{t.tool}{t.ok ? "" : " (failed)"}</span><span>{t.ms} ms</span></li>)}
                  </ul>
                </div>
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
