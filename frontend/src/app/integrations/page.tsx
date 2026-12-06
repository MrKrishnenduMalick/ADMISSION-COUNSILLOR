"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { StaffGate } from "@/components/StaffGate";
import { api, ApiError, when, type RegistryTool, type Step, type VapiHistory, type VapiResult, type VapiStatus } from "@/lib/api";

const BASE = "/api/admin/integrations/vapi";

export default function IntegrationsPage() {
  return <StaffGate>{() => <VapiManager />}</StaffGate>;
}

type Run = { label: string; busy: boolean; result: VapiResult | null; error: string | null };

function VapiManager() {
  const [status, setStatus] = useState<VapiStatus | null>(null);
  const [history, setHistory] = useState<VapiHistory[]>([]);
  const [loadErr, setLoadErr] = useState<{ code: number; msg: string } | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [changeAssistant, setChangeAssistant] = useState(false);
  const [dialog, setDialog] = useState<null | "replace" | "disconnect">(null);

  const refresh = useCallback(async () => {
    try {
      const r = await api<{ status: VapiStatus; history: VapiHistory[] }>(BASE, { staff: true });
      setStatus(r.status); setHistory(r.history); setLoadErr(null);
    } catch (e) {
      setLoadErr({ code: e instanceof ApiError ? e.status : 0, msg: (e as Error).message });
    }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);

  /** Runs one operation. Success is shown only when the backend reports ok after Vapi confirmed every step. */
  async function act(label: string, path: string, body: unknown = {}): Promise<boolean> {
    setRun({ label, busy: true, result: null, error: null });
    try {
      const r = await api<VapiResult>(BASE + path, { json: body, staff: true });
      setRun({ label, busy: false, result: r, error: null });
      setStatus(r.status);
      refresh();
      return r.ok;
    } catch (e) {
      const b = (e instanceof ApiError ? e.body : null) as Partial<VapiResult> | null;
      setRun({ label, busy: false, result: b && b.steps ? { ok: false, steps: b.steps, status: b.status as VapiStatus, detail: b.detail } : null, error: (e as Error).message });
      if (b?.status) setStatus(b.status);
      refresh();
      return false;
    }
  }

  if (loadErr?.code === 403) return <Notice title="Administrators only">Managing the Vapi connection needs the admin password. Sign out and sign in again with the admin password.</Notice>;
  if (loadErr?.code === 503) return <Notice title="Not set up on the server">{loadErr.msg}</Notice>;
  if (loadErr && !status) return <p role="alert" className="mt-8 rounded-lg bg-rose-soft px-4 py-3 text-rose">{loadErr.msg}</p>;
  if (!status) return <p className="mt-8 text-slate">Loading…</p>;

  const busy = !!run?.busy;
  const hasAssistant = status.connected && !!status.assistant_id;

  return (
    <div className="pt-8 pb-16">
      <h1 className="text-3xl font-bold">Vapi connection</h1>
      <p className="mt-1 max-w-3xl text-[15px] text-slate">
        Vapi runs Tara&apos;s voice, model and prompt. Here you connect the one Vapi account Tara uses, choose its assistant, and keep
        Tara&apos;s tools attached to it. Change the model, voice or prompt in the Vapi dashboard; syncing never overwrites them.
      </p>

      <StatusPanel s={status} />

      {run && <RunPanel run={run} onClose={() => setRun(null)} />}

      {!status.connected && <ConnectForm s={status} busy={busy} onSubmit={(b) => act("Connect Vapi", "/connect", b)} />}

      {status.connected && (!hasAssistant || changeAssistant) && (
        <AssistantChoice busy={busy} switching={hasAssistant} current={status.assistant_id || null}
          onCancel={hasAssistant ? () => setChangeAssistant(false) : undefined}
          onCreate={async () => { if (await act("Create new Tara assistant", "/assistant/create", { confirm_replace_link: hasAssistant })) setChangeAssistant(false); }}
          onExisting={async (id, events) => { if (await act("Connect existing assistant", "/assistant/connect", { assistant_id: id, attach_events: events, confirm_replace_link: hasAssistant })) setChangeAssistant(false); }} />
      )}

      {status.connected && (
        <section aria-label="Actions" className="mt-6 rounded-2xl border border-line bg-white p-6">
          <h2 className="text-lg font-bold">Actions</h2>
          <div className="mt-4 flex flex-wrap gap-3">
            <button disabled={busy || !hasAssistant} onClick={() => act("Sync Vapi", "/sync")} className="rounded-lg bg-ink px-5 py-2.5 font-bold text-white disabled:opacity-40">Sync Vapi</button>
            <button disabled={busy} onClick={() => act("Test connection", "/test")} className="rounded-lg border border-ink px-5 py-2.5 font-bold disabled:opacity-40">Test connection</button>
            {hasAssistant && !changeAssistant && <button disabled={busy} onClick={() => setChangeAssistant(true)} className="rounded-lg border border-line px-5 py-2.5 font-semibold disabled:opacity-40">Use a different assistant</button>}
            <span className="grow" />
            <button disabled={busy} onClick={() => setDialog("replace")} className="rounded-lg border border-line px-5 py-2.5 font-semibold disabled:opacity-40">Replace Vapi account</button>
            <button disabled={busy} onClick={() => setDialog("disconnect")} className="rounded-lg px-5 py-2.5 font-semibold text-rose hover:bg-rose-soft disabled:opacity-40">Disconnect Vapi</button>
          </div>
          {!hasAssistant && <p className="mt-3 text-sm text-slate">Sync becomes available once an assistant is connected.</p>}
        </section>
      )}

      <ConfirmDialog open={dialog === "disconnect"} title="Disconnect Vapi?" onClose={() => setDialog(null)}
        confirmLabel="Disconnect" danger busy={busy}
        onConfirm={async () => { await act("Disconnect Vapi", "/disconnect", { confirm: true }); setDialog(null); }}>
        <WhatHappens remove={["The stored Vapi keys, assistant link, tool mappings and sync history in Tara"]}
          keep={["The assistant and tools in your Vapi account — nothing is deleted there", "All conversations, students, enquiries and assistance requests"]}
          after="Voice calls through this assistant stop reaching Tara until you connect again." />
      </ConfirmDialog>

      <ReplaceDialog open={dialog === "replace"} busy={busy} s={status} onClose={() => setDialog(null)}
        onConfirm={async (b) => { const ok = await act("Replace Vapi account", "/replace", { ...b, confirm: true }); if (ok) setDialog(null); return ok; }} />

      {status.connected && <RegistryTable key={`${status.account_fingerprint}-${status.assistant_id}-${status.last_sync_at}`} />}
      <History items={history} />
    </div>
  );
}

// ------------------------------------------------------------------ status
function StatusPanel({ s }: { s: VapiStatus }) {
  if (!s.connected) {
    return (
      <section aria-label="Connection status" className="mt-6 rounded-2xl border border-dashed border-ink-soft/40 bg-white p-6">
        <p className="font-bold">No Vapi account is connected.</p>
        <p className="mt-1 text-[15px] text-slate">
          {s.voice_source === "environment"
            ? "The website's voice button is currently using VAPI_PUBLIC_KEY and VAPI_ASSISTANT_ID from the server environment. Connecting here takes over from them."
            : "The voice button on the student page stays hidden until an account and assistant are connected."}
        </p>
      </section>
    );
  }
  const t = s.tools || { registry: s.registry_tools, mapped: 0, renamed: [] };
  const ready = s.assistant_status === "ready";
  return (
    <section aria-label="Connection status" className="mt-6 grid gap-px overflow-hidden rounded-2xl border border-line bg-line md:grid-cols-3">
      <Cell title="Account">
        <Row k="Status" v={<Badge tone="ok">Connected</Badge>} />
        <Row k="Private key" v={<span className="font-mono">{s.private_key_hint}</span>} hint="Stored encrypted. It is never shown again." />
        <Row k="Public key" v={<span className="break-all font-mono text-[13px]">{s.public_key}</span>} />
        <Row k="Connected" v={`${when(s.connected_at)}${s.connected_by ? ` by ${s.connected_by}` : ""}`} />
      </Cell>
      <Cell title="Assistant">
        {s.assistant_id ? <>
          <Row k="Status" v={<Badge tone={ready ? "ok" : s.assistant_status === "needs attention" ? "bad" : "neutral"}>{s.assistant_status || "unknown"}</Badge>} />
          <Row k="Name" v={s.assistant_name || "—"} />
          <Row k="ID" v={<span className="break-all font-mono text-[13px]">{s.assistant_id}</span>} />
          <Row k="Source" v={s.assistant_mode === "created" ? "Created by Tara" : "Your existing assistant"} />
          <Row k="Call events" v={s.events_attached ? "Sent to Tara" : "Not sent to Tara"} hint={s.events_attached ? undefined : "Tools work. Transcripts and end-of-call reports are only stored if call events are sent to Tara."} />
        </> : <p className="text-[15px] text-slate">No assistant connected yet.</p>}
      </Cell>
      <Cell title="Tools and backend">
        <Row k="Tara tools" v={`${t.mapped} of ${t.registry} synced`} />
        {t.renamed.length > 0 && <Row k="Renamed" v={`${t.renamed.length} use a tara_ name`} hint="Your assistant already had tools with these names; yours were left alone." />}
        <Row k="Backend URL" v={<span className="break-all text-[14px]">{s.server_url}</span>} />
        <Row k="Last sync" v={s.last_sync_at ? <>{when(s.last_sync_at)} {s.last_sync_ok ? <Badge tone="ok">ok</Badge> : <Badge tone="bad">problems</Badge>}</> : "Never"} />
        <Row k="Last test" v={s.last_test_at ? <>{when(s.last_test_at)} {s.last_test_ok ? <Badge tone="ok">passed</Badge> : <Badge tone="bad">failed</Badge>}</> : "Never"} />
      </Cell>
      {s.last_error && (
        <div className="bg-rose-soft px-6 py-3 text-[15px] text-rose md:col-span-3" role="alert"><strong>Last error:</strong> {s.last_error}</div>
      )}
    </section>
  );
}

function Cell({ title, children }: { title: string; children: React.ReactNode }) {
  return <div className="bg-white p-6"><h2 className="mb-3 text-lg font-bold">{title}</h2><dl className="space-y-2">{children}</dl></div>;
}
function Row({ k, v, hint }: { k: string; v: React.ReactNode; hint?: string }) {
  return (
    <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-x-3 text-[15px]">
      <dt className="text-slate">{k}</dt>
      <dd>{v}{hint && <span className="mt-0.5 block text-[13px] text-slate">{hint}</span>}</dd>
    </div>
  );
}
function Badge({ tone, children }: { tone: "ok" | "bad" | "neutral"; children: React.ReactNode }) {
  const c = tone === "ok" ? "bg-teal-soft text-teal" : tone === "bad" ? "bg-rose-soft text-rose" : "bg-paper text-slate";
  return <span className={`inline-block rounded-md px-2 py-0.5 text-[13px] font-bold ${c}`}>{children}</span>;
}

// ------------------------------------------------------------------ operation progress
const MARK: Record<string, { sym: string; cls: string; label: string }> = {
  done: { sym: "✓", cls: "bg-teal-soft text-teal", label: "Done" },
  warning: { sym: "!", cls: "bg-marigold-soft text-marigold", label: "Warning" },
  skipped: { sym: "–", cls: "bg-paper text-slate", label: "Skipped" },
  failed: { sym: "✕", cls: "bg-rose-soft text-rose", label: "Failed" },
};

function RunPanel({ run, onClose }: { run: Run; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (!run.busy) ref.current?.focus(); }, [run.busy]);
  const ok = run.result?.ok && !run.error;
  const steps: Step[] = run.result?.steps || [];
  return (
    <section ref={ref} tabIndex={-1} aria-live="polite" aria-label={`${run.label} progress`}
      className={`mt-6 rounded-2xl border p-6 outline-none ${run.busy ? "border-line bg-white" : ok ? "border-teal/40 bg-white" : "border-rose/40 bg-white"}`}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold">{run.label}</h2>
          {run.busy ? (
            <p className="mt-1 flex items-center gap-2 text-[15px] text-slate"><span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-ink border-t-transparent motion-reduce:animate-none" />
              Working with Vapi… This can take up to a minute if the backend is waking up.</p>
          ) : ok ? (
            <p className="mt-1 font-semibold text-teal">{run.result?.message}</p>
          ) : (
            <p role="alert" className="mt-1 font-semibold text-rose">{run.error || run.result?.message || "The operation did not complete."}</p>
          )}
        </div>
        {!run.busy && <button onClick={onClose} className="rounded-lg px-3 py-1.5 text-sm font-semibold text-slate hover:bg-paper">Dismiss</button>}
      </div>
      {steps.length > 0 && (
        <ol className="mt-4 space-y-2">
          {steps.map((st, i) => (
            <li key={i} className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-x-3 text-[15px]">
              <span aria-label={MARK[st.status].label} className={`grid h-6 w-6 place-items-center rounded-full text-[13px] font-bold ${MARK[st.status].cls}`}>{MARK[st.status].sym}</span>
              <span><strong>{st.step}</strong>{st.detail && <span className="block text-slate">{st.detail}</span>}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ connect
type Creds = { public_key: string; private_key: string; server_url: string };

function guessServer(s: VapiStatus): string {
  if (s.server_url) return s.server_url;
  if (s.default_server_url) return s.default_server_url;
  const env = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
  return env && !/localhost|127\.0\.0\.1/.test(env) ? env : "";
}

function CredentialFields({ v, set }: { v: Creds; set: (c: Creds) => void }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Field label="Private API key" hint="Vapi dashboard › API Keys › Private key. Used only by Tara's server; it is encrypted and never shown again.">
        <input type="password" required autoComplete="off" spellCheck={false} value={v.private_key} onChange={(e) => set({ ...v, private_key: e.target.value })}
          className="mt-1 w-full rounded-lg border border-line px-3 py-2.5 font-mono outline-none focus:border-ink-soft" />
      </Field>
      <Field label="Public key" hint="Vapi dashboard › API Keys › Public key. The website's voice button uses it.">
        <input required autoComplete="off" spellCheck={false} value={v.public_key} onChange={(e) => set({ ...v, public_key: e.target.value })}
          placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" className="mt-1 w-full rounded-lg border border-line px-3 py-2.5 font-mono outline-none focus:border-ink-soft" />
      </Field>
      <Field label="Backend URL" hint="The public address of Tara's FastAPI server. Vapi sends tool calls to this URL + /api/vapi/tools." wide>
        <input required type="url" value={v.server_url} onChange={(e) => set({ ...v, server_url: e.target.value })} placeholder="https://tara-api.onrender.com"
          className="mt-1 w-full rounded-lg border border-line px-3 py-2.5 outline-none focus:border-ink-soft" />
      </Field>
    </div>
  );
}

function Field({ label, hint, wide, children }: { label: string; hint?: string; wide?: boolean; children: React.ReactNode }) {
  return (
    <label className={`block ${wide ? "md:col-span-2" : ""}`}>
      <span className="text-sm font-bold">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[13px] text-slate">{hint}</span>}
    </label>
  );
}

function ConnectForm({ s, busy, onSubmit }: { s: VapiStatus; busy: boolean; onSubmit: (c: Creds) => Promise<boolean> }) {
  const [v, set] = useState<Creds>({ public_key: "", private_key: "", server_url: guessServer(s) });
  return (
    <form aria-label="Connect Vapi" className="mt-6 rounded-2xl border border-line bg-white p-6"
      onSubmit={async (e) => { e.preventDefault(); if (await onSubmit(v)) set({ ...v, private_key: "" }); }}>
      <h2 className="text-lg font-bold">Connect your Vapi account</h2>
      <p className="mt-1 text-[15px] text-slate">Tara checks the private key with Vapi before saving anything.</p>
      <div className="mt-4"><CredentialFields v={v} set={set} /></div>
      <button disabled={busy || !v.private_key || !v.public_key || !v.server_url} className="mt-5 rounded-lg bg-ink px-5 py-2.5 font-bold text-white disabled:opacity-40">
        {busy ? "Connecting…" : "Connect Vapi"}
      </button>
    </form>
  );
}

// ------------------------------------------------------------------ assistant
function AssistantChoice({ busy, switching, current, onCreate, onExisting, onCancel }: {
  busy: boolean; switching: boolean; current: string | null; onCreate: () => void; onExisting: (id: string, events: boolean) => void; onCancel?: () => void;
}) {
  const [id, setId] = useState("");
  const [events, setEvents] = useState(false);
  return (
    <section aria-label="Choose assistant" className="mt-6 rounded-2xl border border-line bg-white p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="text-lg font-bold">{switching ? "Use a different assistant" : "Choose Tara's assistant"}</h2>
        {onCancel && <button onClick={onCancel} className="text-sm font-semibold underline">Cancel</button>}
      </div>
      {switching && <p className="mt-1 text-[15px] text-slate">Assistant {current} stays in your Vapi account; Tara just stops using it.</p>}
      <div className="mt-4 grid gap-6 md:grid-cols-2">
        <div className="rounded-xl bg-paper p-5">
          <h3 className="font-bold">Create a new Tara assistant</h3>
          <p className="mt-1 text-[15px] text-slate">Creates an assistant with Tara&apos;s prompt, a Vapi-hosted model, a multilingual (English and Hindi) transcriber and a voice, then attaches all Tara tools. You can change any of these in Vapi afterwards.</p>
          <button disabled={busy} onClick={onCreate} className="mt-4 rounded-lg bg-ink px-5 py-2.5 font-bold text-white disabled:opacity-40">Create new Tara assistant</button>
        </div>
        <form className="rounded-xl bg-paper p-5" onSubmit={(e) => { e.preventDefault(); onExisting(id.trim(), events); }}>
          <h3 className="font-bold">Connect an existing assistant</h3>
          <p className="mt-1 text-[15px] text-slate">Adds Tara&apos;s tools to an assistant you already have. Its model, voice, transcriber, prompt and your own tools are not changed.</p>
          <label className="mt-3 block">
            <span className="text-sm font-bold">Assistant ID</span>
            <input value={id} onChange={(e) => setId(e.target.value)} spellCheck={false} placeholder="From Vapi › Assistants"
              className="mt-1 w-full rounded-lg border border-line bg-white px-3 py-2.5 font-mono outline-none focus:border-ink-soft" />
          </label>
          <label className="mt-3 flex items-start gap-2 text-[15px]">
            <input type="checkbox" checked={events} onChange={(e) => setEvents(e.target.checked)} className="mt-1.5" />
            <span>Also send call transcripts and end-of-call reports to Tara. <span className="text-slate">This changes the assistant&apos;s server URL; leave it off if another system already receives them.</span></span>
          </label>
          <button disabled={busy || !id.trim()} className="mt-4 rounded-lg bg-ink px-5 py-2.5 font-bold text-white disabled:opacity-40">Connect existing assistant</button>
        </form>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ dialogs
function ConfirmDialog({ open, title, children, confirmLabel, danger, busy, onConfirm, onClose, confirmDisabled }: {
  open: boolean; title: string; children: React.ReactNode; confirmLabel: string; danger?: boolean; busy: boolean;
  onConfirm: () => void; onClose: () => void; confirmDisabled?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby={`dlg-${confirmLabel}`}
      className="m-auto w-[min(40rem,calc(100vw-2rem))] rounded-2xl border border-line p-0 shadow-xl backdrop:bg-ink/40">
      <div className="p-6">
        <h2 id={`dlg-${confirmLabel}`} className="text-xl font-bold">{title}</h2>
        <div className="mt-3">{children}</div>
        <div className="mt-6 flex justify-end gap-3">
          <button type="button" onClick={onClose} disabled={busy} className="rounded-lg border border-line px-5 py-2.5 font-semibold">Cancel</button>
          <button type="button" onClick={onConfirm} disabled={busy || confirmDisabled}
            className={`rounded-lg px-5 py-2.5 font-bold text-white disabled:opacity-40 ${danger ? "bg-rose" : "bg-ink"}`}>{busy ? "Working…" : confirmLabel}</button>
        </div>
      </div>
    </dialog>
  );
}

function WhatHappens({ remove, keep, after }: { remove: string[]; keep: string[]; after?: string }) {
  return (
    <div className="space-y-3 text-[15px]">
      <div><p className="font-bold">Removed from Tara</p><ul className="ml-5 list-disc">{remove.map((x) => <li key={x}>{x}</li>)}</ul></div>
      <div><p className="font-bold">Kept</p><ul className="ml-5 list-disc">{keep.map((x) => <li key={x}>{x}</li>)}</ul></div>
      {after && <p className="text-slate">{after}</p>}
    </div>
  );
}

function ReplaceDialog({ open, busy, s, onClose, onConfirm }: { open: boolean; busy: boolean; s: VapiStatus; onClose: () => void; onConfirm: (c: Creds) => Promise<boolean> }) {
  const [v, set] = useState<Creds>({ public_key: "", private_key: "", server_url: guessServer(s) });
  const [understood, setUnderstood] = useState(false);
  useEffect(() => { if (open) { set({ public_key: "", private_key: "", server_url: guessServer(s) }); setUnderstood(false); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <ConfirmDialog open={open} title="Replace the Vapi account" confirmLabel="Replace account" busy={busy} onClose={onClose}
      confirmDisabled={!understood || !v.private_key || !v.public_key || !v.server_url}
      onConfirm={async () => { if (await onConfirm(v)) set({ ...v, private_key: "" }); }}>
      <WhatHappens remove={[`The current account's keys (${s.private_key_hint || "—"}), assistant link and tool mappings`, "Sync and test history for that account"]}
        keep={["The old account's assistant and tools in Vapi — nothing is deleted there", "All conversations, students, enquiries and assistance requests"]}
        after="The new keys are checked with Vapi first. If they are rejected, the current account stays connected." />
      <div className="mt-4"><CredentialFields v={v} set={set} /></div>
      <label className="mt-4 flex items-start gap-2 text-[15px]">
        <input type="checkbox" checked={understood} onChange={(e) => setUnderstood(e.target.checked)} className="mt-1.5" />
        <span>I understand that calls to the old account&apos;s assistant will stop reaching Tara.</span>
      </label>
    </ConfirmDialog>
  );
}

// ------------------------------------------------------------------ registry + history
function RegistryTable() {
  const [tools, setTools] = useState<RegistryTool[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  return (
    <details className="mt-6 rounded-2xl border border-line bg-white p-6"
      onToggle={(e) => { if ((e.target as HTMLDetailsElement).open && !tools) api<{ tools: RegistryTool[] }>(BASE + "/registry", { staff: true }).then((r) => setTools(r.tools)).catch((x) => setErr((x as Error).message)); }}>
      <summary className="cursor-pointer text-lg font-bold">Tool registry</summary>
      <p className="mt-1 text-[15px] text-slate">The tools Tara&apos;s backend can run for Vapi. Each one Tara creates in Vapi is marked as Tara-managed in its description; Sync only ever changes marked tools.</p>
      {err && <p role="alert" className="mt-3 text-rose">{err}</p>}
      {tools && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[42rem] text-left text-[14px]">
            <thead className="text-slate"><tr><th className="py-2 pr-3 font-semibold">Tool</th><th className="pr-3 font-semibold">Name in Vapi</th><th className="pr-3 font-semibold">Required</th><th className="pr-3 font-semibold">Version</th><th className="font-semibold">In Vapi</th></tr></thead>
            <tbody className="divide-y divide-line">
              {tools.map((t) => (
                <tr key={t.internal_name} title={t.description}>
                  <td className="py-2 pr-3 font-mono">{t.internal_name}</td>
                  <td className="pr-3 font-mono">{t.synced_vapi_name || t.vapi_name}</td>
                  <td className="pr-3">{t.required.join(", ") || "—"}</td>
                  <td className="pr-3 font-mono">{t.version}</td>
                  <td>{t.vapi_tool_id ? (t.synced_version === t.version ? <Badge tone="ok">synced</Badge> : <Badge tone="bad">out of date</Badge>) : <Badge tone="neutral">not synced</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  );
}

const ACTION: Record<string, string> = {
  connect: "Connected", create_assistant: "Created assistant", connect_existing: "Connected existing assistant", sync: "Synced",
  test: "Tested connection", disconnect: "Disconnected", replace: "Replaced account",
};

function History({ items }: { items: VapiHistory[] }) {
  if (!items.length) return null;
  return (
    <section aria-label="Connection history" className="mt-6 rounded-2xl border border-line bg-white p-6">
      <h2 className="text-lg font-bold">History</h2>
      <ul className="mt-3 divide-y divide-line text-[15px]">
        {items.map((h) => (
          <li key={h.id} className="flex flex-wrap items-baseline gap-x-3 py-2">
            <span className="w-40 shrink-0 text-slate">{when(h.created_at)}</span>
            <span className="font-semibold">{ACTION[h.action] || h.action}</span>
            {!h.ok && <Badge tone="bad">failed</Badge>}
            <span className="text-slate">{h.actor}</span>
            {h.detail && h.detail !== "ok" && <span className="basis-full pl-0 text-[14px] text-slate sm:basis-auto">{h.detail}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Notice({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-xl pt-16">
      <h1 className="text-2xl font-bold">{title}</h1>
      <p className="mt-2 text-[15px] text-slate">{children}</p>
    </div>
  );
}
