import type {
  AmendmentRow, Assessment, AssessmentSummary, AuditEvent, CatalogueEntry, ConflictRow, DocumentRow, FactValue,
  FormSpec, Meta, Page, Passage, Questions, Report, Review, ReviewDecision, RiskClass, Rule, Stats,
} from "./types";

// Connection settings: build-time env first, then anything saved on the Settings page.
const STORE = "medclassify.connection";

export interface Connection { baseUrl: string; apiKey: string }

export function getConnection(): Connection {
  let saved: Partial<Connection> = {};
  try { saved = JSON.parse(localStorage.getItem(STORE) || "{}"); } catch { /* storage unavailable */ }
  return {
    baseUrl: (saved.baseUrl || import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/+$/, ""),
    apiKey: saved.apiKey ?? import.meta.env.VITE_API_KEY ?? "",
  };
}

export function saveConnection(c: Connection) {
  try { localStorage.setItem(STORE, JSON.stringify(c)); } catch { /* storage unavailable */ }
}

export class ApiError extends Error {
  status: number;
  details: unknown;
  constructor(status: number, message: string, details?: unknown) {
    super(message); this.status = status; this.details = details;
  }
}

function describe(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d: { loc?: unknown[]; msg?: string }) =>
      `${(d.loc || []).filter((x) => x !== "body").join(".") || "request"}: ${d.msg}`).join("; ");
  }
  return "The server rejected the request.";
}

async function request<T>(path: string, init: RequestInit = {}, raw = false): Promise<T> {
  const { baseUrl, apiKey } = getConnection();
  const headers: Record<string, string> = { Accept: raw ? "text/markdown" : "application/json" };
  if (init.body) headers["Content-Type"] = "application/json";
  if (apiKey) headers["X-API-Key"] = apiKey;
  let res: Response;
  try {
    res = await fetch(`${baseUrl}${path}`, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } });
  } catch {
    throw new ApiError(0, `Can't reach the API at ${baseUrl}. Check the address on the Settings page and that the server is running.`);
  }
  if (!res.ok) {
    let body: { detail?: unknown } = {};
    try { body = await res.json(); } catch { /* not JSON */ }
    if (res.status === 401) throw new ApiError(401, "The API key was missing or wrong. Update it on the Settings page.");
    throw new ApiError(res.status, describe(body.detail), body.detail);
  }
  return (raw ? res.text() : res.json()) as Promise<T>;
}

const qs = (p: Record<string, string | number | boolean | undefined | null>) => {
  const s = new URLSearchParams();
  Object.entries(p).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") s.set(k, String(v)); });
  const t = s.toString();
  return t ? `?${t}` : "";
};

export const api = {
  health: () => request<{ status: string; engine_loaded: boolean }>("/api/health"),
  meta: () => request<Meta>("/api/meta"),
  formSpec: () => request<FormSpec>("/api/form-spec"),
  stats: () => request<Stats>("/api/stats"),

  preview: (body: Record<string, FactValue>) =>
    request<Report>("/api/assessments/preview", { method: "POST", body: JSON.stringify(body) }),
  create: (body: Record<string, FactValue>, createdBy?: string) =>
    request<Assessment>(`/api/assessments${qs({ created_by: createdBy })}`, { method: "POST", body: JSON.stringify(body) }),
  list: (p: { q?: string; decision_status?: string; review_status?: string; limit?: number; offset?: number }) =>
    request<Page<AssessmentSummary>>(`/api/assessments${qs(p)}`),
  get: (id: string) => request<Assessment>(`/api/assessments/${id}`),
  markdown: (id: string) => request<string>(`/api/assessments/${id}/report.md`, {}, true),
  questions: (id: string) => request<Questions>(`/api/assessments/${id}/questions`),
  reassess: (id: string, updates: Record<string, FactValue>) =>
    request<Assessment>(`/api/assessments/${id}/reassess`, { method: "POST", body: JSON.stringify({ updates }) }),
  history: (id: string) => request<AssessmentSummary[]>(`/api/assessments/${id}/history`),
  audit: (id: string) => request<AuditEvent[]>(`/api/assessments/${id}/audit`),
  review: (id: string, body: { reviewer: string; reviewer_role?: string; decision: ReviewDecision; final_class?: RiskClass | null; comments?: string }) =>
    request<Review>(`/api/assessments/${id}/reviews`, { method: "POST", body: JSON.stringify(body) }),

  rules: () => request<Rule[]>("/api/rules"),
  rule: (id: string) => request<Rule>(`/api/rules/${encodeURIComponent(id)}`),
  catalogue: (q: string, riskClass?: string) => request<CatalogueEntry[]>(`/api/catalogue/search${qs({ q, k: 25, risk_class: riskClass })}`),
  catalogueEntry: (id: string) => request<{ entry: CatalogueEntry; same_device_entries: CatalogueEntry[] }>(`/api/catalogue/${id}`),
  evidence: (q: string, docType?: string) => request<Passage[]>(`/api/evidence/search${qs({ q, k: 8, doc_type: docType })}`),
  conflicts: (p: { conflict_type?: string; q?: string }) => request<{ total: number; items: ConflictRow[] }>(`/api/conflicts${qs({ ...p, limit: 200 })}`),
  documents: () => request<DocumentRow[]>("/api/documents"),
  amendments: () => request<AmendmentRow[]>("/api/amendments"),
};
