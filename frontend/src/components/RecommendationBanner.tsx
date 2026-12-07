import type { PlanResponse } from "../types";

export function RecommendationBanner({ plan }: { plan: PlanResponse }) {
  const best = plan.routes.find((r) => r.id === plan.recommendation.route_id);
  if (!best) return null;
  const blocked = plan.recommendation.all_routes_blocked;
  return (
    <div className={`banner ${blocked ? "warn" : "good"}`} role="status">
      <div className="banner-title">{blocked ? "⚠ No safe route at this departure time" : `★ Recommended: ${best.label}`}</div>
      <p>{plan.recommendation.reason}</p>
      {plan.notes.map((n) => (
        <p key={n} className="note">
          ℹ {n}
        </p>
      ))}
    </div>
  );
}
