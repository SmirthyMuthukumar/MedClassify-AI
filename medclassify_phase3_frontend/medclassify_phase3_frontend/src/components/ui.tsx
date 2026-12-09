import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { useId } from "react";
import type { DecisionStatus, FactValue } from "../lib/types";
import { DECISION_LABEL, reviewLabel } from "../lib/format";
import { IconAlert } from "./icons";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export function Button({ variant = "primary", className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "quiet" | "danger";
}) {
  const v = {
    primary: "bg-registry text-white hover:bg-registry-dark disabled:bg-muted/50",
    secondary: "bg-surface text-ink ring-1 ring-line hover:ring-ink-soft disabled:text-muted",
    quiet: "text-registry hover:bg-registry-wash disabled:text-muted",
    danger: "bg-risk-d text-white hover:brightness-110",
  }[variant];
  return <button className={cx("inline-flex items-center justify-center gap-2 rounded-md px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed", v, className)} {...p} />;
}

export function Panel({ title, action, children, className, tone }: {
  title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; tone?: "plain" | "attention";
}) {
  return (
    <section className={cx("rounded-lg bg-surface ring-1", tone === "attention" ? "ring-risk-b/50" : "ring-line", className)}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-line-soft px-5 py-3">
          <h2 className="text-[15px] font-semibold">{title}</h2>
          {action}
        </header>
      )}
      <div className="px-5 py-4">{children}</div>
    </section>
  );
}

export function DecisionBadge({ status }: { status: DecisionStatus }) {
  const s = {
    PROPOSED: "bg-registry-wash text-registry-dark",
    PROPOSED_LOW_CONFIDENCE: "bg-risk-b-wash text-[#7a5410]",
    ABSTAINED: "bg-line-soft text-ink-soft",
  }[status];
  return <span className={cx("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium", s)}>{DECISION_LABEL[status]}</span>;
}

export function ReviewBadge({ status }: { status: string }) {
  const s = status === "PENDING_HUMAN_REVIEW" ? "text-[#7a5410] ring-risk-b/40"
    : status === "REVIEWED_REJECTED" ? "text-risk-d ring-risk-d/40"
    : status === "REVIEWED_NEEDS_INFO" ? "text-ink-soft ring-line" : "text-registry-dark ring-registry/40";
  return <span className={cx("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1", s)}>{reviewLabel(status)}</span>;
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-6 text-sm text-muted" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-line border-t-registry" />
      {label}
    </div>
  );
}

export function ErrorNote({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-md bg-risk-d-wash px-4 py-3 text-sm text-risk-d">
      <IconAlert className="mt-0.5 shrink-0" />
      <div className="flex-1">{error.message}</div>
      {onRetry && <button className="font-medium underline" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-md border border-dashed border-line px-4 py-6 text-center text-sm text-muted">{children}</div>;
}

export function Field({ label, hint, children, htmlFor }: { label: ReactNode; hint?: ReactNode; children: ReactNode; htmlFor?: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-ink">{label}</label>
      {children}
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}

const inputCls = "w-full rounded-md bg-surface px-3 py-2 text-sm ring-1 ring-line placeholder:text-muted/70 focus:outline-none focus:ring-2 focus:ring-registry";
export const Input = (p: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cx(inputCls, p.className)} />;
export const Textarea = (p: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea rows={3} {...p} className={cx(inputCls, "resize-y", p.className)} />;
export const Select = (p: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cx(inputCls, "pr-8", p.className)} />;

/** Yes / No / Unknown. Unknown is a real answer: the engine reports it as an open question. */
export function TriState({ value, onChange, label, name }: { value: FactValue | undefined; onChange: (v: boolean | null) => void; label: string; name: string }) {
  const id = useId();
  const opts: [string, boolean | null][] = [["Yes", true], ["No", false], ["Unknown", null]];
  const current = value === undefined ? null : value;
  return (
    <fieldset className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
      <legend className="sr-only">{label}</legend>
      <span id={id} className="text-sm text-ink sm:max-w-[34rem]">{label}</span>
      <div role="radiogroup" aria-labelledby={id} className="inline-flex shrink-0 overflow-hidden rounded-md ring-1 ring-line">
        {opts.map(([t, v]) => {
          const on = current === v;
          return (
            <button key={t} type="button" role="radio" aria-checked={on} name={name}
                    onClick={() => onChange(v)}
                    className={cx("px-3 py-1.5 text-xs font-medium transition-colors",
                      on ? (v === null ? "bg-line-soft text-ink" : "bg-ink text-white") : "bg-surface text-muted hover:text-ink",
                      t !== "Yes" && "border-l border-line")}>
              {t}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string; count?: number }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-line">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
                className={cx("-mb-px whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium",
                  value === t.id ? "border-registry text-ink" : "border-transparent text-muted hover:text-ink")}>
          {t.label}{t.count !== undefined && <span className="ml-1.5 text-xs text-muted">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function PageHeader({ title, intro, action }: { title: string; intro?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        {intro && <p className="mt-1 max-w-2xl text-sm text-muted">{intro}</p>}
      </div>
      {action}
    </div>
  );
}

export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-muted">
          <tr className="border-b border-line">{head.map((h, i) => <th key={i} scope="col" className="px-3 py-2 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line-soft">{children}</tbody>
      </table>
    </div>
  );
}
export const Td = ({ children, className }: { children: ReactNode; className?: string }) =>
  <td className={cx("px-3 py-2.5 align-top", className)}>{children}</td>;
