// Small, dependency-free charts for the ML explanation.
import type { RiskClass } from "../lib/types";

const COLOR: Record<RiskClass, string> = { A: "var(--color-risk-a)", B: "var(--color-risk-b)", C: "var(--color-risk-c)", D: "var(--color-risk-d)" };

export function ProbabilityBars({ probs, predicted }: { probs: Partial<Record<RiskClass, number>>; predicted: RiskClass }) {
  return (
    <div className="space-y-2" role="list" aria-label="Model probability for each class">
      {(["A", "B", "C", "D"] as RiskClass[]).map((k) => {
        const p = probs[k] ?? 0;
        return (
          <div key={k} role="listitem" className="grid grid-cols-[1.5rem_1fr_3rem] items-center gap-3 text-sm">
            <span className="font-serif font-semibold" style={{ color: COLOR[k] }}>{k}</span>
            <div className="h-2.5 rounded-full bg-line-soft">
              <div className="h-full rounded-full" style={{ width: `${Math.max(1, p * 100)}%`, background: COLOR[k], opacity: k === predicted ? 1 : 0.45 }} />
            </div>
            <span className="text-right tabular-nums text-muted">{Math.round(p * 100)}%</span>
          </div>
        );
      })}
    </div>
  );
}

/** Diverging bars: tokens pushing towards (right) or away from (left) the predicted class. */
export function ContributionBars({ features, klass }: { features: [string, number][]; klass: RiskClass }) {
  const max = Math.max(...features.map(([, v]) => Math.abs(v)), 0.001);
  return (
    <div className="space-y-1.5" role="list" aria-label={`Token contributions towards Class ${klass}`}>
      <div className="grid grid-cols-[minmax(7rem,12rem)_1fr_1fr_3.5rem] gap-2 text-xs text-muted">
        <span>Token</span><span className="text-right">Against {klass}</span><span>Towards {klass}</span><span />
      </div>
      {features.map(([t, v]) => (
        <div key={t} role="listitem" className="grid grid-cols-[minmax(7rem,12rem)_1fr_1fr_3.5rem] items-center gap-2 text-sm">
          <span className="truncate font-medium" title={t}>{t}</span>
          <div className="flex justify-end">{v < 0 && <div className="h-2.5 rounded-l-full bg-muted/60" style={{ width: `${(-v / max) * 100}%` }} />}</div>
          <div>{v > 0 && <div className="h-2.5 rounded-r-full" style={{ width: `${(v / max) * 100}%`, background: COLOR[klass] }} />}</div>
          <span className="text-right tabular-nums text-xs text-muted">{v > 0 ? "+" : ""}{v.toFixed(2)}</span>
        </div>
      ))}
    </div>
  );
}
