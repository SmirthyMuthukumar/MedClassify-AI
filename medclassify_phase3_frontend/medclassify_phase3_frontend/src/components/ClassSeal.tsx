// The class seal: a stamped dial showing where the proposed class sits on the A-D scale.
// An abstention renders as an empty, dashed seal - no class is implied.
import type { DecisionStatus, RiskClass } from "../lib/types";

const COLORS: Record<RiskClass, string> = {
  A: "var(--color-risk-a)", B: "var(--color-risk-b)", C: "var(--color-risk-c)", D: "var(--color-risk-d)",
};
const ORDER: RiskClass[] = ["A", "B", "C", "D"];

export function ClassSeal({ klass, status, size = 132, animate = true }: {
  klass: RiskClass | null; status: DecisionStatus; size?: number; animate?: boolean;
}) {
  const abstained = status === "ABSTAINED" || !klass;
  const color = abstained ? "var(--color-abstain)" : COLORS[klass!];
  const r = 44;
  // four arc segments on the outer ring, one per class, from 200deg to -20deg (left to right across the top)
  const arc = (i: number) => {
    const span = 220 / 4, gap = 6;
    const a0 = (200 - i * span - gap / 2) * Math.PI / 180;
    const a1 = (200 - (i + 1) * span + gap / 2) * Math.PI / 180;
    const p = (a: number) => `${50 + r * Math.cos(a)} ${50 - r * Math.sin(a)}`;
    return `M ${p(a0)} A ${r} ${r} 0 0 1 ${p(a1)}`;
  };
  const label = abstained ? "No class proposed" : `Proposed class ${klass}${status === "PROPOSED_LOW_CONFIDENCE" ? ", low confidence" : ""}`;
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" role="img" aria-label={label}
         className={animate ? "seal-arrive shrink-0" : "shrink-0"}>
      {ORDER.map((c, i) => (
        <g key={c}>
          <path d={arc(i)} stroke={COLORS[c]} strokeWidth={c === klass && !abstained ? 7 : 3}
                strokeLinecap="round" fill="none" opacity={abstained ? 0.25 : c === klass ? 1 : 0.35} />
          {(() => {
            const a = (200 - (i + 0.5) * 55) * Math.PI / 180;
            return <text x={50 + 33 * Math.cos(a)} y={50 - 33 * Math.sin(a) + 2.6} textAnchor="middle" fontSize="7.5"
                         fontWeight={c === klass ? 700 : 500} fill={c === klass && !abstained ? COLORS[c] : "var(--color-muted)"}
                         fontFamily="var(--font-sans)">{c}</text>;
          })()}
        </g>
      ))}
      <circle cx="50" cy="58" r="23" fill="var(--color-surface)" stroke={color} strokeWidth="2"
              strokeDasharray={abstained ? "3.5 3" : status === "PROPOSED_LOW_CONFIDENCE" ? "9 3" : undefined} />
      <text x="50" y="66.5" textAnchor="middle" fontSize={abstained ? 20 : 26} fontWeight="600" fill={color}
            fontFamily="var(--font-serif)">{abstained ? "–" : klass}</text>
    </svg>
  );
}

export function ClassChip({ klass, muted }: { klass: string | null | undefined; muted?: boolean }) {
  if (!klass || !"ABCD".includes(klass)) return <span className="text-muted">–</span>;
  const k = klass as RiskClass;
  return (
    <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-full px-1.5 font-serif text-[13px] font-semibold"
          style={{ color: COLORS[k], background: muted ? "transparent" : `var(--color-risk-${k.toLowerCase()}-wash)`,
                   boxShadow: `inset 0 0 0 1px ${COLORS[k]}` }}
          aria-label={`Class ${k}`}>{k}</span>
  );
}
