"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { StaffGate } from "@/components/StaffGate";
import { api, human, type Overview } from "@/lib/api";

const STAGE: Record<string, string> = {
  intention: "Understanding the goal", background: "Academic background", goal: "Interests and goal", programmes: "Suitable programmes",
  eligibility: "Eligibility", finance: "Fees and scholarships", tradeoffs: "Comparing options", pathway: "Career pathway",
  roadmap: "Roadmap", next_action: "Agreeing the next step", done: "Next step agreed",
};
const OUTCOME: Record<string, string> = {
  resolved_by_tara: "Answered by Tara", human_assistance_requested: "Asked for the admission team", in_progress: "Still talking",
};

export default function DashboardPage() {
  return <StaffGate>{() => <Dashboard />}</StaffGate>;
}

function Dashboard() {
  const [o, setO] = useState<Overview | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const load = () => api<Overview>("/api/dashboard/overview", { staff: true }).then((x) => { setO(x); setErr(null); }).catch((e) => setErr((e as Error).message));
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, []);

  if (err && !o) return <p role="alert" className="mt-8 rounded-lg bg-rose-soft px-4 py-3 text-rose">{err}</p>;
  if (!o) return <p className="mt-8 text-slate">Loading…</p>;
  const a = o.assistance;
  const open = a.pending + a.in_progress;
  const maxProg = Math.max(1, ...o.programme_interest.map((x) => x.count));
  const maxStage = Math.max(1, ...o.decision_progress.map((x) => x.count));

  return (
    <div className="pt-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">Admissions dashboard</h1>
          <p className="mt-1 text-[15px] text-slate">Live figures from stored conversations and requests. Refreshes every 15 seconds.</p>
        </div>
        {o.store.kind === "memory" && (
          <p className="rounded-lg bg-marigold-soft px-3 py-2 text-sm">Running without Supabase: these figures are lost when the server restarts.</p>
        )}
        {o.store.errors > 0 && <p role="alert" className="rounded-lg bg-rose-soft px-3 py-2 text-sm text-rose">{o.store.errors} database write(s) failed since start-up. Check the server logs.</p>}
      </div>

      <section aria-label="Requests that need the team" className="mt-6 rounded-2xl border border-line bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="text-xl font-bold">Waiting for the admission team</h2>
          <Link href="/requests" className="text-sm font-semibold underline">Open the request queue</Link>
        </div>
        <div className="mt-4 flex flex-wrap items-end gap-x-10 gap-y-4">
          <p><span className="font-display text-5xl font-bold tabular-nums">{open}</span> <span className="text-slate">open request{open === 1 ? "" : "s"}</span></p>
          <dl className="flex flex-wrap gap-x-8 gap-y-2 text-[15px]">
            <Stat k="Not yet assigned" v={a.unassigned} alert={a.unassigned > 0} />
            <Stat k="High priority" v={a.high_priority_open} alert={a.high_priority_open > 0} />
            <Stat k="Callbacks booked" v={a.callbacks_scheduled} />
            <Stat k="Team alert delivered" v={a.notification_delivered} />
            <Stat k="Resolved" v={a.resolved} />
          </dl>
        </div>
        <p className="mt-3 text-sm text-slate">{a.total} request{a.total === 1 ? "" : "s"} in total, from {a.share_of_conversations}% of conversations.</p>
      </section>

      <section aria-label="Conversations" className="mt-6 grid gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-5">
        <Tile k="Conversations" v={o.conversations} />
        <Tile k="Active now" v={o.active_conversations} />
        <Tile k="Ended" v={o.completed_conversations} />
        <Tile k="By voice" v={o.voice_conversations} />
        <Tile k="Leads with consent" v={o.leads} />
      </section>

      {o.wellbeing && (
        <section aria-label="Wellbeing support" className="mt-6 rounded-2xl border border-line bg-white p-6">
          <h2 className="text-lg font-bold">Wellbeing support</h2>
          <p className="text-sm text-slate">Counts only. What students said about how they feel is never stored, so it can&apos;t be shown here.</p>
          <dl className="mt-3 flex flex-wrap gap-x-10 gap-y-3 text-[15px]">
            <Stat k="Conversations with wellbeing support" v={o.wellbeing.conversations_with_support} />
            <Stat k="Safety responses given" v={o.wellbeing.safety_responses} />
            <Stat k="Psychology questions answered" v={o.wellbeing.information_only} />
            <Stat k="Wellbeing call-backs requested" v={o.wellbeing.callbacks_requested} alert={o.wellbeing.callbacks_requested > 0} />
          </dl>
          {o.wellbeing.callbacks_requested > 0 && (
            <p className="mt-3 text-[15px]">Wellbeing call-backs are high priority in the <Link href="/requests" className="font-semibold underline">request queue</Link>. The team isn&apos;t a crisis service: if a student seems in danger on the call, direct them to 112 or Tele-MANAS (14416).</p>
          )}
        </section>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-line bg-white p-6">
          <h2 className="text-lg font-bold">Where students are in their decision</h2>
          <p className="text-sm text-slate">The next step each conversation reached. Average progress {o.average_progress ?? 0}%.</p>
          {o.decision_progress.length === 0 ? <p className="mt-3 text-[15px] text-slate">No conversations yet.</p> : (
            <ul className="mt-3 space-y-2">
              {o.decision_progress.map((x) => <Bar key={x.next_stage} label={STAGE[x.next_stage] || human(x.next_stage)} n={x.count} max={maxStage} />)}
            </ul>
          )}
        </section>
        <section className="rounded-2xl border border-line bg-white p-6">
          <h2 className="text-lg font-bold">Programmes students are considering</h2>
          {o.programme_interest.length === 0 ? <p className="mt-3 text-[15px] text-slate">No programmes discussed yet.</p> : (
            <ul className="mt-3 space-y-2">
              {o.programme_interest.slice(0, 8).map((x) => <Bar key={x.course_id} label={x.name} n={x.count} max={maxProg} />)}
            </ul>
          )}
        </section>
        <section className="rounded-2xl border border-line bg-white p-6">
          <h2 className="text-lg font-bold">How conversations ended</h2>
          {o.outcomes.length === 0 ? <p className="mt-3 text-[15px] text-slate">No summaries saved yet.</p> : (
            <ul className="mt-3 divide-y divide-line text-[15px]">
              {o.outcomes.map((x) => <li key={x.outcome} className="flex justify-between py-1.5"><span>{OUTCOME[x.outcome] || human(x.outcome)}</span><strong className="tabular-nums">{x.count}</strong></li>)}
            </ul>
          )}
        </section>
        <section className="rounded-2xl border border-line bg-white p-6">
          <h2 className="text-lg font-bold">What students are interested in</h2>
          {o.student_interests.length === 0 ? <p className="mt-3 text-[15px] text-slate">None recorded yet.</p> : (
            <p className="mt-3 flex flex-wrap gap-2">
              {o.student_interests.map((x) => <span key={x.interest} className="rounded-lg bg-paper px-3 py-1 text-[15px] first-letter:uppercase">{human(x.interest)} <strong className="tabular-nums">{x.count}</strong></span>)}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

function Stat({ k, v, alert }: { k: string; v: number; alert?: boolean }) {
  return <div><dt className="text-slate">{k}</dt><dd className={`text-2xl font-bold tabular-nums ${alert ? "text-rose" : ""}`}>{v}</dd></div>;
}
function Tile({ k, v }: { k: string; v: number }) {
  return <div className="bg-white px-5 py-4"><p className="text-sm text-slate">{k}</p><p className="font-display text-3xl font-bold tabular-nums">{v}</p></div>;
}
function Bar({ label, n, max }: { label: string; n: number; max: number }) {
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 text-[15px]">
      <span className="truncate">{label}</span><strong className="tabular-nums">{n}</strong>
      <span className="col-span-2 mt-0.5 h-2 overflow-hidden rounded-full bg-paper"><span className="block h-full rounded-full bg-ink-soft" style={{ width: `${(n / max) * 100}%` }} /></span>
    </li>
  );
}
