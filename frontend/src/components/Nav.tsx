"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getStaff, setStaff, type StaffSession } from "@/lib/api";

const PUBLIC = [
  { href: "/", label: "Talk to Tara" },
  { href: "/knowledge", label: "Knowledge" },
];
const STAFF = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/requests", label: "Requests" },
  { href: "/conversations", label: "Conversations" },
  { href: "/tool-logs", label: "Tool logs" },
  { href: "/integrations", label: "Vapi" },
];

export function Nav() {
  const path = usePathname();
  const [staff, setS] = useState<StaffSession | null>(null);
  useEffect(() => {
    const sync = () => setS(getStaff());
    sync();
    window.addEventListener("tara-staff", sync);
    return () => window.removeEventListener("tara-staff", sync);
  }, []);
  const links = [...PUBLIC, ...STAFF];

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-ink font-display text-lg font-bold text-white shadow-sm">A</span>
          <span className="leading-tight">
            <span className="block font-display text-lg font-bold tracking-tight text-ink">Adamas University</span>
            <span className="block text-[13px] text-slate">Admissions 2027-28</span>
          </span>
        </Link>
        <nav aria-label="Main navigation" className="flex flex-wrap items-center gap-1 rounded-2xl border border-slate-200 bg-slate-50/80 p-1 text-sm">
          {links.map((item) => {
            const active = item.href === "/" ? path === "/" : path.startsWith(item.href);
            return (
              <Link key={item.href} href={item.href} aria-current={active ? "page" : undefined}
                className={`rounded-xl px-3 py-2 font-semibold transition-colors ${active ? "bg-ink text-white shadow-sm" : "text-slate-600 hover:bg-white hover:text-ink"}`}>
                {item.label}
              </Link>
            );
          })}
          {staff && (
            <button onClick={() => setStaff(null)} className="rounded-xl px-3 py-2 font-semibold text-slate-600 hover:bg-white hover:text-ink" title={`Signed in as ${staff.staff_name}`}>
              Sign out
            </button>
          )}
        </nav>
      </div>
    </header>
  );
}
