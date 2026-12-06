"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { StaffGate } from "@/components/StaffGate";
import { api, when } from "@/lib/api";

type Item = { id: string; created_at: string; session_id: string; tool: string; ok: boolean; ms: number | null; args: Record<string, unknown> | null; error: string | null };
type Logs = { items: Item[]; matched: number; total: number; summary: { tool: string; calls: number; failed: number; avg_ms: number }[] };

export default function Page() {
  return <StaffGate>{() => <ToolLogs />}</StaffGate>;
}

function ToolLogs() {
  const [data, setData] = useState<Logs | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tool, setTool] = useState("");
  const [outcome, setOutcome] = useState("");

  useEffect(() => {
    const load = () => {
      const p = new URLSearchParams();
      if (tool) p.set("tool", tool);
      if (outcome) p.set("outcome", outcome);
      api<Logs>(`/api/dashboard/tool-logs${p.size ? "?" + p.toString() : ""}`, { staff: true }).then((d) => { setData(d); setErr(null); }).catch((e) => setErr((e as Error).message));
    };
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [tool, outcome]);

  return (
    <div className="pt-8 pb-16">
      <h1 className="text-3xl font-bold">Tool logs</h1>
      <p className="mt-1 max-w-3xl text-[15px] text-slate">Every lookup Tara ran, from voice calls (via Vapi) and text chat. Personal details are masked, and nothing a student said about their wellbeing is logged.</p>
      {err && <p role="alert" className="mt-4 rounded-lg bg-rose-soft px-3 py-2 text-rose">{err}</p>}
      {!data && !err && <p className="mt-6 text-slate">Loading…</p>}
      {data && (
        <>
          {data.summary.length > 0 && (
            <section aria-label="Calls by tool" className="mt-6 rounded-2xl border border-line bg-white p-6">
              <h2 className="text-lg font-bold">{data.total} call{data.total === 1 ? "" : "s"} by tool</h2>
              <ul className="mt-3 grid gap-x-8 gap-y-1 text-[15px] sm:grid-cols-2 lg:grid-cols-3">
                {data.summary.map((s) => (
                  <li key={s.tool} className="flex justify-between gap-3 border-b border-line py-1">
                    <button onClick={() => setTool(tool === s.tool ? "" : s.tool)} className={`truncate text-left font-mono text-[14px] ${tool === s.tool ? "font-bold underline" : "hover:underline"}`}>{s.tool}</button>
                    <span className="tabular-nums">{s.calls}{s.failed > 0 && <span className="text-rose"> · {s.failed} failed</span>} <span className="text-slate">{s.avg_ms} ms</span></span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <label className="text-[15px]">Tool{" "}
              <select value={tool} onChange={(e) => setTool(e.target.value)} className="ml-1 rounded-lg border border-line bg-white px-2 py-1.5">
                <option value="">All tools</option>
                {data.summary.map((s) => <option key={s.tool} value={s.tool}>{s.tool}</option>)}
              </select>
            </label>
            <label className="text-[15px]">Result{" "}
              <select value={outcome} onChange={(e) => setOutcome(e.target.value)} className="ml-1 rounded-lg border border-line bg-white px-2 py-1.5">
                <option value="">Any</option><option value="ok">Succeeded</option><option value="failed">Failed</option>
              </select>
            </label>
            <span className="text-sm text-slate">{data.matched} matching{data.matched > data.items.length ? `, showing the latest ${data.items.length}` : ""}</span>
          </div>
          {data.items.length === 0 ? (
            <p className="mt-4 rounded-xl border border-dashed border-line bg-white p-5 text-slate">{data.total === 0 ? "No tool calls yet. They appear here as soon as Tara looks something up." : "No calls match these filters."}</p>
          ) : (
            <div className="mt-4 overflow-x-auto rounded-xl border border-line bg-white">
              <table className="w-full min-w-[44rem] text-left text-[14px]">
                <thead className="bg-paper text-slate"><tr><th className="px-4 py-2 font-semibold">When</th><th className="font-semibold">Tool</th><th className="font-semibold">Result</th><th className="font-semibold">Arguments</th><th className="px-4 font-semibold">Conversation</th></tr></thead>
                <tbody className="divide-y divide-line">
                  {data.items.map((i) => (
                    <tr key={i.id}>
                      <td className="whitespace-nowrap px-4 py-2 text-slate">{when(i.created_at)}</td>
                      <td className="font-mono">{i.tool}</td>
                      <td>{i.ok ? <span className="text-teal">ok</span> : <span className="text-rose" title={i.error || undefined}>failed</span>}<span className="text-slate"> {i.ms ?? "—"} ms</span></td>
                      <td className="max-w-[22rem] truncate font-mono text-[13px]" title={JSON.stringify(i.args)}>{i.args && Object.keys(i.args).length ? JSON.stringify(i.args) : "—"}</td>
                      <td className="px-4"><Link href={`/conversations?id=${i.session_id}`} className="font-mono text-[13px] underline">{String(i.session_id).slice(0, 8)}</Link></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
