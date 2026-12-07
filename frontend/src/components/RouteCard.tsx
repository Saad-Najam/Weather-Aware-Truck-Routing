import { formatDuration, formatMiles, formatTime } from "../lib/format";
import { RISK_COLORS, RISK_ORDER } from "../lib/risk";
import type { Route } from "../types";
import { RiskChip } from "./RiskChip";

interface Props {
  route: Route;
  color: string;
  selected: boolean;
  onSelect: () => void;
}

export function RouteCard({ route, color, selected, onSelect }: Props) {
  const m = route.summary.miles_by_risk;
  const levelOfAvg = Math.round(route.summary.avg_risk);
  return (
    <button type="button" className={`route-card${selected ? " selected" : ""}`} onClick={onSelect} aria-pressed={selected} style={{ ["--route" as string]: color }}>
      <div className="route-card-head">
        <span className="route-dot" />
        <strong>{route.label}</strong>
        {route.recommended && <span className="badge recommended">★ Recommended</span>}
        {route.tags.map((t) => (
          <span key={t} className="badge">
            {t}
          </span>
        ))}
        <span className="rank muted">#{route.rank}</span>
      </div>

      <div className="route-card-stats">
        <div>
          <span className="big">{formatDuration(route.duration_seconds)}</span>
          <span className="muted small">drive time</span>
        </div>
        <div>
          <span className="big">{formatMiles(route.distance_miles)}</span>
          <span className="muted small">distance</span>
        </div>
        <div>
          <span className="big">{formatTime(route.arrival_time, false)}</span>
          <span className="muted small">arrive</span>
        </div>
      </div>

      <div className="riskbar" role="img" aria-label={RISK_ORDER.map((k) => `${Math.round(m[k])} miles ${k.replace("_", " ")}`).join(", ")}>
        {RISK_ORDER.map((k, i) => (m[k] > 0 ? <span key={k} style={{ flexGrow: m[k], background: RISK_COLORS[i] }} title={`${Math.round(m[k])} mi ${k.replace("_", " ")}`} /> : null))}
      </div>

      <div className="route-card-risk">
        <span>
          Avg risk <strong>{route.summary.avg_risk.toFixed(2)}</strong> <RiskChip level={levelOfAvg} compact />
        </span>
        <span>
          Severe <strong>{Math.round(m.severe)}</strong> mi
        </span>
        <span>
          High <strong>{Math.round(m.high)}</strong> mi
        </span>
        {m.no_travel > 0 && (
          <span className="danger">
            No Travel <strong>{Math.round(m.no_travel)}</strong> mi
          </span>
        )}
      </div>
    </button>
  );
}
