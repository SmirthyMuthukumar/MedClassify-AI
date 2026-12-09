import type { DecisionStatus } from "./types";

export const DECISION_LABEL: Record<DecisionStatus, string> = {
  PROPOSED: "Class proposed",
  PROPOSED_LOW_CONFIDENCE: "Proposed, low confidence",
  ABSTAINED: "No class proposed",
};

export function reviewLabel(s: string) {
  const m: Record<string, string> = {
    PENDING_HUMAN_REVIEW: "Awaiting review",
    REVIEWED_ACCEPTED: "Accepted",
    REVIEWED_MODIFIED: "Modified by reviewer",
    REVIEWED_REJECTED: "Rejected",
    REVIEWED_NEEDS_INFO: "More information needed",
  };
  return m[s] ?? s;
}

export function factLabel(name: string) {
  return name.replace(/^ivd_/, "IVD ").replace(/_/g, " ").replace(/\bcns\b/i, "CNS").replace(/^\w/, (c) => c.toUpperCase());
}

export function formatValue(v: unknown) {
  if (v === true) return "Yes";
  if (v === false) return "No";
  if (v === null || v === undefined || v === "") return "Unknown";
  return String(v).replace(/_/g, " ");
}

export function date(s: string | null | undefined) {
  if (!s) return "Undated";
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export function dateTime(s: string) {
  const d = new Date(s.endsWith("Z") || /[+-]\d\d:\d\d$/.test(s) ? s : s + "Z");
  return d.toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export const pct = (x: number) => `${Math.round(x * 100)}%`;

export function download(filename: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function inferredSource(src: string) {
  const m = src.match(/^inferred:'?(.*?)'?$/);
  return m ? m[1] : src;
}
