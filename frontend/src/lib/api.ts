export const API = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

const TOKEN_KEY = "tara.staff";
export type StaffSession = { token: string; staff_name: string; expires_at: number; role?: "admin" | "staff" };

/** Staff token lives in sessionStorage: it is cleared when the tab closes and is never put in a URL. */
export function getStaff(): StaffSession | null {
  try {
    const raw = sessionStorage.getItem(TOKEN_KEY);
    if (!raw) return null;
    const s = JSON.parse(raw) as StaffSession;
    if (!s.token || s.expires_at * 1000 < Date.now()) { sessionStorage.removeItem(TOKEN_KEY); return null; }
    return s;
  } catch { return null; }
}
export function setStaff(s: StaffSession | null) {
  try { if (s) sessionStorage.setItem(TOKEN_KEY, JSON.stringify(s)); else sessionStorage.removeItem(TOKEN_KEY); } catch { /* storage unavailable */ }
  if (typeof window !== "undefined") window.dispatchEvent(new Event("tara-staff"));
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: unknown) { super(message); }
}

export async function api<T>(path: string, init?: { method?: string; json?: unknown; staff?: boolean }): Promise<T> {
  const headers: Record<string, string> = {};
  if (init?.json !== undefined) headers["Content-Type"] = "application/json";
  if (init?.staff) {
    const s = getStaff();
    if (s) headers["Authorization"] = `Bearer ${s.token}`;
  }
  let r: Response;
  try {
    r = await fetch(API + path, {
      method: init?.method || (init?.json !== undefined ? "POST" : "GET"),
      headers, body: init?.json !== undefined ? JSON.stringify(init.json) : undefined, cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "The counsellor service isn't reachable. Check that the backend is running and NEXT_PUBLIC_API_URL is correct.");
  }
  if (r.status === 401 && init?.staff) { setStaff(null); throw new ApiError(401, "Your staff session has ended. Sign in again."); }
  if (!r.ok) {
    let detail = "";
    let body: unknown;
    try { body = await r.json(); const b = body as { detail?: unknown; error?: unknown }; detail = typeof b.detail === "string" ? b.detail : typeof b.error === "string" ? b.error : ""; } catch { /* not json */ }
    throw new ApiError(r.status, detail || `Request failed (${r.status})`, body);
  }
  return r.json() as Promise<T>;
}

export const inr = (n?: number | null) => (n == null ? "—" : "₹" + Math.round(n).toLocaleString("en-IN"));
export function when(s?: string | null) {
  if (!s) return "—";
  const d = new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : s + "Z");
  // Admissions runs on India time, whatever timezone the viewer's device is in.
  return isNaN(d.getTime()) ? s : d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" });
}
export const human = (s?: string | null) => (s ? s.replace(/_/g, " ").replace(/\bai\b/gi, "AI").replace(/\bml\b/gi, "ML") : "—");

// ------------------------------------------------------------------ student side
export type Reply = { agent: "tara"; text: string };
export type AssistanceState = { stage: string; reason_code: string | null; reference: string | null; references: string[] } | null;
export type JourneyStage = { key: string; label: string; done: boolean };
export type Journey = { completed: string[]; next: string | null; progress: number; stages: JourneyStage[] } | null;
export type Roadmap = { course_id: string; course: string; steps: { phase: string; action: string; fact_type: string; evidence: string | null }[]; note: string } | null;
export type Conflict = { field: string; values: { value: unknown; speaker: string }[] };
export type DecisionResult = {
  status: string; intent: string; checks: { check: string; result: string; detail?: string }[]; options: unknown[];
  missing_information: string[]; next_question: string | null; uncertainty: string[]; evidence_ids: string[];
};
export type Resource = { name: string; number?: string; alt?: string; note: string; source: string };
export type WellbeingState = { active: boolean; tier: string | null; risk: string; crisis: boolean; private: boolean; resources: Resource[] };
export type Turn = {
  session_id: string; replies: Reply[]; intents: string[]; underlying: string[]; trees: string[];
  tools_used: string[]; decision_path: string[]; profile: Record<string, unknown>;
  escalation: { should_offer: boolean; reason_code: string | null; blocked_by: string[] } | null;
  assistance: AssistanceState; journey: Journey; result: DecisionResult; wellbeing?: WellbeingState;
};
export type SessionView = {
  session_id: string; continue_code: string; channel: string; status: string; profile: Record<string, unknown>;
  transcript: { role: string; agent: string | null; text: string; ts: number; private?: boolean }[];
  tool_calls: { tool: string; ok: boolean; ms: number }[]; recommended_courses: string[];
  assistance: AssistanceState; journey: Journey; roadmap: Roadmap; conflicts: Conflict[];
  duration_seconds: number; resumed_from: string | null; wellbeing?: WellbeingState;
};
export type StudentRequestView = {
  reference: string; status: string; priority: string; notification_status: string; assigned_to: string | null;
  callback_scheduled_at: string | null; preferred_callback_time: string | null; created_at: string; resolved_at: string | null; phone: string;
};
export type PublicConfig = {
  university: string; agent: string; cycle: string; store: string; dashboard_auth_configured: boolean;
  voice: { available: boolean; public_key: string | null; assistant_id: string | null; source?: "dashboard" | "environment" | null };
};

// ------------------------------------------------------------------ staff side
export type AssistanceRequest = {
  reference: string; status: "pending" | "in_progress" | "resolved" | "closed"; priority: "high" | "medium" | "normal";
  reason_code: string; reason: string | null; summary: string | null; preferred_callback_time: string | null;
  notification_status: "not_configured" | "pending" | "delivered" | "failed"; notification_error?: string | null;
  stage: "recorded" | "notification_pending" | "notification_delivered" | "staff_assigned" | "callback_scheduled" | "resolved" | "closed"; stage_label: string;
  assigned_to: string | null; assigned_at: string | null;
  callback_scheduled_at: string | null; resolved_at: string | null; created_at: string; updated_at: string;
  channel: string | null; session_id: string | null; consent_contact: boolean; student_name: string; phone: string; email: string | null;
  profile: Record<string, unknown>;
};
export type RequestEvent = { id: string; created_at: string; event_type: string; actor: string; from_value: string | null; to_value: string | null; note: string | null };
export type RequestDetail = {
  request: AssistanceRequest; events: RequestEvent[]; notes: { id: string; author: string; note: string; created_at: string }[];
  previous_requests: AssistanceRequest[]; next_recommended_action: string;
  conversation: { id: string; channel: string; started_at: string; summary: string | null; journey_stage: string | null; transcript: { role: string; text: string }[] } | null;
};
export type Overview = {
  conversations: number; active_conversations: number; completed_conversations: number; voice_conversations: number; leads: number;
  outcomes: { outcome: string; count: number }[]; decision_progress: { next_stage: string; count: number }[]; average_progress: number | null;
  programme_interest: { course_id: string; name: string; count: number }[]; student_interests: { interest: string; count: number }[];
  assistance: { total: number; pending: number; in_progress: number; resolved: number; closed: number; unassigned: number; high_priority_open: number;
    notification_delivered: number; callbacks_scheduled: number; share_of_conversations: number };
  store: { kind: string; errors: number; last_error: string | null };
  wellbeing?: { conversations_with_support: number; safety_responses: number; information_only: number; callbacks_requested: number };
};

// ------------------------------------------------------------------ Vapi Integration Manager (admin)
export type StepStatus = "done" | "warning" | "skipped" | "failed";
export type Step = { step: string; status: StepStatus; detail: string };
export type VapiStatus = {
  connected: boolean; registry_tools: number; encryption: string;
  voice_source?: string | null; default_server_url?: string | null;
  public_key?: string; private_key_hint?: string; account_fingerprint?: string; connected_at?: string; connected_by?: string;
  server_url?: string; assistant_id?: string | null; assistant_name?: string | null; assistant_mode?: "created" | "existing" | null;
  assistant_status?: string; events_attached?: boolean; tools?: { registry: number; mapped: number; renamed: string[] };
  last_sync_at?: string | null; last_sync_ok?: boolean | null; last_sync_report?: { steps?: Step[]; created?: string[]; updated?: string[]; unchanged?: string[]; renamed?: { tool: string; as: string; reason: string }[] } | null;
  last_test_at?: string | null; last_test_ok?: boolean | null; last_error?: string | null; secret_rotated_at?: string | null;
};
export type VapiResult = { ok: boolean; message?: string; detail?: string; steps: Step[]; status: VapiStatus };
export type VapiHistory = { id: string; action: string; actor: string | null; ok: boolean; detail: string | null; assistant_id: string | null; created_at: string };
export type RegistryTool = {
  internal_name: string; vapi_name: string; description: string; endpoint: string; method: string; required: string[]; auth: string;
  version: string; active: boolean; parameter_names: string[]; vapi_tool_id: string | null; synced_vapi_name: string | null; synced_version: string | null;
};
