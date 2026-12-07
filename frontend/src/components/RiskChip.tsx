import { RISK_COLORS, RISK_LABELS } from "../lib/risk";

export function RiskChip({ level, compact = false }: { level: number; compact?: boolean }) {
  return (
    <span className={`risk-chip level-${level}${compact ? " compact" : ""}`} style={{ ["--c" as string]: RISK_COLORS[level] }}>
      {RISK_LABELS[level]}
    </span>
  );
}
