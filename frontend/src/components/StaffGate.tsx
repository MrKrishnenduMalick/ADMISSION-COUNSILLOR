"use client";

import { useEffect, useState } from "react";
import { api, getStaff, setStaff, type StaffSession } from "@/lib/api";

/** Renders children only for a signed-in staff member; otherwise shows the sign-in form. */
export function StaffGate({ children }: { children: (staff: StaffSession) => React.ReactNode }) {
  const [staff, setS] = useState<StaffSession | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const sync = () => setS(getStaff());
    sync(); setReady(true);
    window.addEventListener("tara-staff", sync);
    return () => window.removeEventListener("tara-staff", sync);
  }, []);

  if (!ready) return null;
  return staff ? <>{children(staff)}</> : <SignIn />;
}

function SignIn() {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = await api<StaffSession>("/api/admin/login", { json: { staff_name: name.trim(), password } });
      setStaff(r);
    } catch (e) {
      const m = (e as Error).message;
      setErr(/503|not configured/i.test(m) ? "Staff sign-in isn't set up on the server yet. Set DASHBOARD_PASSWORD and SESSION_SECRET on the backend." : m);
    }
    setBusy(false);
  }

  return (
    <div className="mx-auto max-w-md pt-16">
      <h1 className="text-3xl font-bold">Admission team sign-in</h1>
      <p className="mt-2 text-slate">The dashboard shows students&apos; contact details, so it is for the Adamas admission team only.</p>
      <form onSubmit={submit} className="mt-6 space-y-4 rounded-2xl border border-line bg-white p-6 shadow-sm">
        <label className="block">
          <span className="text-sm font-bold">Your name</span>
          <input required value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={60}
            className="mt-1 w-full rounded-lg border border-line px-3 py-2.5 outline-none focus:border-ink-soft" />
          <span className="mt-1 block text-sm text-slate">Shown on every change you make to a request.</span>
        </label>
        <label className="block">
          <span className="text-sm font-bold">Team or admin password</span>
          <input required type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password"
            className="mt-1 w-full rounded-lg border border-line px-3 py-2.5 outline-none focus:border-ink-soft" />
        </label>
        {err && <p role="alert" className="rounded-lg bg-rose-soft px-3 py-2 text-[15px] text-rose">{err}</p>}
        <button disabled={busy || !name.trim() || !password} className="w-full rounded-lg bg-ink py-3 font-bold text-white disabled:opacity-40">
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
