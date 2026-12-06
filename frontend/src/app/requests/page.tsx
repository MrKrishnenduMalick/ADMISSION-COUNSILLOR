"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { StaffGate } from "@/components/StaffGate";
import { api, human, when, type AssistanceRequest, type RequestDetail, type StaffSession } from "@/lib/api";

const FILTERS = [
  { key: "open", label: "Open" },
  { key: "pending", label: "Pending" },
  { key: "in_progress", label: "In progress" },
  { key: "resolved", label: "Resolved" },
  { key: "closed", label: "Closed" },
  { key: "all", label: "All" },
];
const STATUS_STYLE: Record<string, string> = {
  pending: "bg-marigold-soft text-ink",
  in_progress: "bg-blue-50 text-ink",
  resolved: "bg-teal-soft text-teal",
  closed: "bg-paper text-slate",
};
const PRIORITY_STYLE: Record<string, string> = { high: "text-rose font-bold", medium: "text-ink font-bold", normal: "text-slate" };
const NEXT: Record<string, { to: string; label: string }[]> = {
  pending: [{ to: "in_progress", label: "Start working on it" }, { to: "resolved", label: "Mark resolved" }, { to: "closed", label: "Close without action" }],
  in_progress: [{ to: "resolved", label: "Mark resolved" }, { to: "pending", label: "Move back to pending" }, { to: "closed", label: "Close without action" }],
  resolved: [{ to: "in_progress", label: "Reopen" }],
  closed: [{ to: "pending", label: "Reopen" }],
};

export default function RequestsPage() {
  return <StaffGate>{(staff) => <Suspense><Requests staff={staff} /></Suspense>}</StaffGate>;
}

function Requests({ staff }: { staff: StaffSession }) {
  const params = useSearchParams();
  const router = useRouter();
  const ref = params.get("ref");
  const filter = params.get("status") || "open";
  const [rows, setRows] = useState<AssistanceRequest[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [term, setTerm] = useState("");
  useEffect(() => { const t = setTimeout(() => setTerm(search.trim()), 300); return () => clearTimeout(t); }, [search]);

  const load = useCallback(() => {
    const p = new URLSearchParams();
    if (filter !== "all") p.set("status", filter);
    if (term) p.set("q", term);
    api<AssistanceRequest[]>(`/api/dashboard/requests${p.size ? "?" + p.toString() : ""}`, { staff: true }).then((r) => { setRows(r); setErr(null); }).catch((e) => setErr((e as Error).message));
  }, [filter, term]);
  useEffect(() => { load(); const t = setInterval(load, 15000); return () => clearInterval(t); }, [load]);

  const go = (next: { ref?: string | null; status?: string }) => {
    const p = new URLSearchParams();
    const st = next.status ?? filter;
    if (st !== "open") p.set("status", st);
    const r = next.ref === undefined ? ref : next.ref;
    if (r) p.set("ref", r);
    router.push(`/requests${p.size ? "?" + p.toString() : ""}`);
  };

  return (
    <div className="grid gap-8 pt-8 lg:grid-cols-[400px_minmax(0,1fr)]">
      <section aria-label="Request queue" className={ref ? "hidden lg:block" : ""}>
        <h1 className="text-3xl font-bold">Requests</h1>
        <p className="mt-1 text-[15px] text-slate">Students who asked Tara for the admission team. Each one gave consent to be contacted.</p>
        <div role="tablist" aria-label="Filter by status" className="mt-4 flex flex-wrap gap-1">
          {FILTERS.map((f) => (
            <button key={f.key} role="tab" aria-selected={filter === f.key} onClick={() => go({ status: f.key, ref: null })}
              className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${filter === f.key ? "bg-ink text-white" : "border border-line bg-white text-ink-soft hover:border-ink-soft"}`}>
              {f.label}
            </button>
          ))}
        </div>
        <label className="mt-3 block">
          <span className="sr-only">Search requests</span>
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by reference, name or last 4 digits of phone"
            className="w-full rounded-lg border border-line bg-white px-3 py-2 text-[15px] outline-none focus:border-ink-soft" />
        </label>
        {err && <p role="alert" className="mt-3 rounded-lg bg-rose-soft px-3 py-2 text-rose">{err}</p>}
        {rows && rows.length === 0 && (
          <p className="mt-6 rounded-xl border border-dashed border-line bg-white p-5 text-slate">
            {term ? `No requests match “${term}”.` : filter === "open" ? "No open requests. New ones appear here as soon as a student confirms them with Tara." : "Nothing with this status."}
          </p>
        )}
        <ul className="mt-4 divide-y divide-line overflow-hidden rounded-xl border border-line bg-white">
          {rows?.map((r) => (
            <li key={r.reference}>
              <button onClick={() => go({ ref: r.reference })} aria-current={r.reference === ref ? "true" : undefined}
                className={`w-full px-4 py-3 text-left ${r.reference === ref ? "bg-marigold-soft" : "hover:bg-paper"}`}>
                <div className="flex items-baseline justify-between gap-2">
                  <strong>{r.student_name}</strong>
                  <span className={`rounded px-2 py-0.5 text-xs font-bold ${STATUS_STYLE[r.status]}`}>{human(r.status)}</span>
                </div>
                <p className="mt-0.5 line-clamp-1 text-[15px]">{r.reason || human(r.reason_code)}</p>
                <p className="mt-0.5 flex flex-wrap gap-x-3 text-sm text-slate">
                  <span className={r.stage === "notification_pending" ? "font-semibold text-rose" : "text-ink-soft"}>{r.stage_label}</span>
                  <span className={PRIORITY_STYLE[r.priority]}>{r.priority === "normal" ? "Normal" : r.priority === "high" ? "High priority" : "Medium priority"}</span>
                  <span>{r.assigned_to ? `With ${r.assigned_to}` : "Unassigned"}</span>
                  <span>{when(r.created_at)}</span>
                </p>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section aria-label="Request detail" className="min-w-0">
        {ref ? <Detail key={ref} refId={ref} staff={staff} onBack={() => go({ ref: null })} onChanged={load} />
          : <p className="mt-14 hidden text-slate lg:block">Choose a request to see the student&apos;s details, what Tara already found out, and to record what the team did.</p>}
      </section>
    </div>
  );
}

function Detail({ refId, staff, onBack, onChanged }: { refId: string; staff: StaffSession; onBack: () => void; onChanged: () => void }) {
  const [d, setD] = useState<RequestDetail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState("");
  const [assignee, setAssignee] = useState("");
  const [callback, setCallback] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => api<RequestDetail>(`/api/dashboard/requests/${refId}`, { staff: true })
    .then((x) => { setD(x); setAssignee(x.request.assigned_to || ""); setCallback(toLocalInput(x.request.callback_scheduled_at)); })
    .catch((e) => setErr((e as Error).message)), [refId]);
  useEffect(() => { load(); }, [load]);

  async function save(changes: Record<string, unknown>, done: string) {
    setSaving(true); setErr(null); setMsg(null);
    try {
      await api(`/api/dashboard/requests/${refId}`, { method: "PATCH", json: changes, staff: true });
      setMsg(done); setNote("");
      await load(); onChanged();
    } catch (e) { setErr((e as Error).message); }
    setSaving(false);
  }

  const [retryNote, setRetryNote] = useState<{ ok: boolean; text: string } | null>(null);
  async function retry() {
    setSaving(true); setRetryNote(null);
    try {
      const res = await api<{ ok: boolean; error: string | null }>(`/api/dashboard/requests/${refId}/notify`, { json: {}, staff: true });
      setRetryNote(res.ok ? { ok: true, text: "Alert delivered to the team's notification channel." } : { ok: false, text: res.error || "Delivery failed again." });
      await load(); onChanged();
    } catch (e) { setRetryNote({ ok: false, text: (e as Error).message }); }
    setSaving(false);
  }

  if (err && !d) return <p role="alert" className="mt-8 rounded-lg bg-rose-soft px-4 py-3 text-rose">{err}</p>;
  if (!d) return <p className="mt-8 text-slate">Loading…</p>;
  const r = d.request;
  const p = r.profile || {};

  return (
    <article>
      <button onClick={onBack} className="mb-3 text-sm font-semibold text-ink-soft underline lg:hidden">Back to the queue</button>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm text-slate">Reference {r.reference}</p>
          <h2 className="text-2xl font-bold">{r.student_name}</h2>
          <p className="mt-1 text-[15px]">{r.reason || human(r.reason_code)}</p>
        </div>
        <span className={`rounded-lg px-3 py-1 text-sm font-bold ${STATUS_STYLE[r.status]}`}>{human(r.status)}</span>
      </div>

      {/* Each of these is a separate fact. None implies another. */}
      <ol aria-label="Where this request stands" className="mt-5 grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-5">
        <Ledger done label="Recorded" value={when(r.created_at)} />
        <Ledger done={r.notification_status === "delivered"} warn={r.notification_status === "failed" || r.notification_status === "pending"} label="Team notified"
          value={r.notification_status === "delivered" ? "Delivered" : r.notification_status === "failed" ? `Delivery failed${r.notification_error ? ` (${r.notification_error})` : ""}`
            : r.notification_status === "pending" ? "Pending — not confirmed" : "No notifier set up"} />
        <Ledger done={!!r.assigned_to} label="Assigned" value={r.assigned_to || "Not yet"} />
        <Ledger done={!!r.callback_scheduled_at} label="Callback booked" value={r.callback_scheduled_at ? when(r.callback_scheduled_at) : "Not yet"} />
        <Ledger done={r.status === "resolved"} label="Resolved" value={r.resolved_at ? when(r.resolved_at) : "Not yet"} />
      </ol>
      <p className="mt-2 text-sm text-slate">Stage: <strong className="text-ink">{r.stage_label}</strong>. Suggested next step: <strong className="text-ink">{d.next_recommended_action}</strong></p>
      {r.stage === "notification_pending" && (
        <div className="mt-3 flex flex-wrap items-center gap-3 rounded-lg bg-rose-soft px-4 py-3 text-[15px]">
          <span>The team alert for this request hasn&apos;t been delivered. Nobody has been notified automatically.</span>
          <button disabled={saving} onClick={retry} className="rounded-lg bg-ink px-3 py-1.5 text-sm font-bold text-white disabled:opacity-40">{saving ? "Sending…" : "Send the alert again"}</button>
          {retryNote && !retryNote.ok && <p role="alert" className="basis-full font-semibold text-rose">{retryNote.text}</p>}
        </div>
      )}
      {retryNote?.ok && <p role="status" className="mt-3 rounded-lg bg-teal-soft px-4 py-2 font-semibold text-teal">{retryNote.text}</p>}

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <section className="rounded-xl border border-line bg-white p-5">
          <h3 className="font-bold">Contact</h3>
          <dl className="mt-2 space-y-1 text-[15px]">
            <Row k="Phone"><a href={`tel:${r.phone}`} className="font-bold underline">{r.phone}</a></Row>
            {r.email && <Row k="Email">{r.email}</Row>}
            <Row k="Best time">{r.preferred_callback_time || "Any time"}</Row>
            <Row k="Consent">{r.consent_contact ? "Agreed to be contacted" : "No consent recorded"}</Row>
            <Row k="Came from">{r.channel === "voice" ? "Voice call" : "Text chat"}</Row>
            <Row k="Priority">
              <select value={r.priority} disabled={saving} onChange={(e) => save({ priority: e.target.value }, "Priority updated.")}
                className="rounded-md border border-line bg-white px-2 py-0.5" aria-label="Priority">
                <option value="high">High</option><option value="medium">Medium</option><option value="normal">Normal</option>
              </select>
            </Row>
          </dl>
        </section>
        <section className="rounded-xl border border-line bg-white p-5">
          <h3 className="font-bold">What Tara already knows</h3>
          {r.reason_code === "wellbeing_support" && (
            <p className="mt-2 rounded-lg bg-marigold-soft px-3 py-2 text-[15px]">
              This student asked for a call after a wellbeing conversation. What they shared was not recorded, so start by asking how they are.
              The team isn&apos;t a crisis service: if they may be in danger, guide them to 112 or Tele-MANAS (14416) straight away.
            </p>
          )}
          {r.summary && <p className="mt-2 text-[15px]">{r.summary}</p>}
          <dl className="mt-2 space-y-1 text-[15px]">
            {p.qualification ? <Row k="Qualification">{String(p.qualification)}{p.stream ? `, ${p.stream}` : ""}</Row> : null}
            {p.marks_12 != null ? <Row k="Class 12">{String(p.marks_12)}%</Row> : null}
            {p.marks_ug != null ? <Row k="Graduation">{String(p.marks_ug)}%</Row> : null}
            {Array.isArray(p.interests) && p.interests.length ? <Row k="Interests">{(p.interests as string[]).join(", ")}</Row> : null}
            {Array.isArray(p.course_interest) && p.course_interest.length ? <Row k="Programmes">{(p.course_interest as string[]).join(", ")}</Row> : null}
            {p.budget ? <Row k="Budget">{String(p.budget)}</Row> : null}
          </dl>
          {r.session_id && <Link href={`/conversations?id=${r.session_id}`} className="mt-3 inline-block text-sm font-semibold underline">Read the full conversation</Link>}
          {d.previous_requests.length > 0 && <p className="mt-2 text-sm text-slate">{d.previous_requests.length} earlier request(s) from this number.</p>}
        </section>
      </div>

      <section className="mt-6 rounded-xl border border-line bg-white p-5">
        <h3 className="font-bold">Update</h3>
        <p className="text-sm text-slate">Changes are recorded under your name, {staff.staff_name}.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {NEXT[r.status].map((n) => (
            <button key={n.to} disabled={saving} onClick={() => save({ status: n.to }, `Moved to ${human(n.to)}.`)}
              className={`rounded-lg px-3 py-2 text-sm font-bold disabled:opacity-40 ${n.to === "resolved" ? "bg-teal text-white" : "border border-line bg-white hover:border-ink-soft"}`}>
              {n.label}
            </button>
          ))}
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <form onSubmit={(e) => { e.preventDefault(); save({ assigned_to: assignee.trim() || null }, assignee.trim() ? `Assigned to ${assignee.trim()}.` : "Unassigned."); }}>
            <label className="text-sm font-bold" htmlFor="assignee">Assigned to</label>
            <div className="mt-1 flex gap-2">
              <input id="assignee" value={assignee} onChange={(e) => setAssignee(e.target.value)} placeholder="Team member's name" maxLength={80}
                className="min-w-0 flex-1 rounded-lg border border-line px-3 py-2 outline-none focus:border-ink-soft" />
              {!assignee && <button type="button" onClick={() => setAssignee(staff.staff_name)} className="rounded-lg border border-line px-3 text-sm">Me</button>}
              <button disabled={saving || assignee.trim() === (r.assigned_to || "")} className="rounded-lg bg-ink px-3 text-sm font-bold text-white disabled:opacity-40">Save</button>
            </div>
          </form>
          <form onSubmit={(e) => { e.preventDefault(); save({ callback_scheduled_at: callback ? callback + ":00+05:30" : null }, callback ? "Callback booked." : "Callback cleared."); }}>
            <label className="text-sm font-bold" htmlFor="callback">Callback booked for (India time)</label>
            <div className="mt-1 flex gap-2">
              <input id="callback" type="datetime-local" value={callback} onChange={(e) => setCallback(e.target.value)}
                className="min-w-0 flex-1 rounded-lg border border-line px-3 py-2 outline-none focus:border-ink-soft" />
              <button disabled={saving || callback === toLocalInput(r.callback_scheduled_at)} className="rounded-lg bg-ink px-3 text-sm font-bold text-white disabled:opacity-40">Save</button>
            </div>
            <span className="mt-1 block text-sm text-slate">Only book a time you have agreed with the student.</span>
          </form>
        </div>
        <form className="mt-4" onSubmit={(e) => { e.preventDefault(); if (note.trim()) save({ note: note.trim() }, "Note added."); }}>
          <label className="text-sm font-bold" htmlFor="note">Add a note</label>
          <textarea id="note" value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={2000} placeholder="What happened on the call, what was promised…"
            className="mt-1 w-full rounded-lg border border-line px-3 py-2 outline-none focus:border-ink-soft" />
          <button disabled={saving || !note.trim()} className="mt-1 rounded-lg bg-ink px-4 py-2 text-sm font-bold text-white disabled:opacity-40">Add note</button>
        </form>
        <div aria-live="polite">
          {msg && <p className="mt-3 rounded-lg bg-teal-soft px-3 py-2 text-[15px] text-teal">{msg}</p>}
          {err && <p role="alert" className="mt-3 rounded-lg bg-rose-soft px-3 py-2 text-[15px] text-rose">{err}</p>}
        </div>
      </section>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <section>
          <h3 className="font-bold">History</h3>
          <ol className="mt-2 space-y-2 border-l-2 border-line pl-4 text-[15px]">
            {[...d.events].reverse().map((e) => (
              <li key={e.id}>
                <span className="block text-sm text-slate">{when(e.created_at)}, {e.actor}</span>
                <span>{eventText(e)}</span>
                {e.note && e.event_type !== "note_added" && <span className="block text-sm text-slate">{e.note}</span>}
              </li>
            ))}
          </ol>
        </section>
        <section>
          <h3 className="font-bold">Notes</h3>
          {d.notes.length === 0 ? <p className="mt-2 text-[15px] text-slate">No notes yet.</p> : (
            <ul className="mt-2 space-y-2">
              {[...d.notes].reverse().map((n) => (
                <li key={n.id} className="rounded-lg bg-white px-4 py-2 text-[15px]"><span className="block text-sm text-slate">{n.author}, {when(n.created_at)}</span>{n.note}</li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </article>
  );
}

function eventText(e: { event_type: string; from_value: string | null; to_value: string | null; note: string | null }) {
  switch (e.event_type) {
    case "recorded": return "Request recorded by Tara";
    case "status_changed": return `Status: ${human(e.from_value)} to ${human(e.to_value)}`;
    case "assigned": return `Assigned to ${e.to_value}`;
    case "unassigned": return "Unassigned";
    case "priority_changed": return `Priority: ${e.from_value} to ${e.to_value}`;
    case "callback_scheduled": return `Callback booked for ${when(e.to_value)}`;
    case "callback_cleared": return "Callback time cleared";
    case "note_added": return `Note: ${e.note}`;
    case "notification_delivered": return "Team notification delivered";
    case "notification_failed": return "Team notification failed";
    case "notification_pending": return "Team notification pending";
    case "notification_not_configured": return "No team notifier is set up, so nobody was alerted automatically";
    case "duplicate_contact": return "The student asked again; Tara pointed them to this open request";
    default: return human(e.event_type);
  }
}

function toLocalInput(iso: string | null) {
  if (!iso) return "";
  const m = iso.match(/^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})/);
  return m ? m[1] : "";
}

function Ledger({ label, value, done, warn }: { label: string; value: string; done?: boolean; warn?: boolean }) {
  return (
    <li className={`px-4 py-3 ${done ? "bg-teal-soft" : warn ? "bg-rose-soft" : "bg-white"}`}>
      <span className="flex items-center gap-1.5 text-sm font-bold">
        <span aria-hidden="true" className={`inline-block h-2.5 w-2.5 rounded-full ${done ? "bg-teal" : warn ? "bg-rose" : "border-2 border-slate-300"}`} />
        {label}
      </span>
      <span className={`mt-0.5 block text-[15px] ${done ? "text-ink" : warn ? "text-rose" : "text-slate"}`}>{value}</span>
      <span className="sr-only">{done ? "done" : "not done"}</span>
    </li>
  );
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="flex justify-between gap-4"><dt className="text-slate">{k}</dt><dd className="text-right">{children}</dd></div>;
}
