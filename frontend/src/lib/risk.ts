import type { RiskKey } from "../types";

// Presentation only: levels and their meaning are decided by the backend.
export const RISK_ORDER: RiskKey[] = ["low", "moderate", "high", "severe", "no_travel"];

export const RISK_LABELS = ["Low", "Moderate", "High", "Severe", "No Travel"];

export const RISK_COLORS = ["#2f9e5f", "#e8b923", "#f0842c", "#d63c3c", "#5a1d6b"];

export const riskColor = (level: number) => RISK_COLORS[Math.max(0, Math.min(4, Math.round(level)))];

/** Colour for a fractional level (heatmap), interpolated between the level colours. */
export function blendRiskColor(level: number): [number, number, number] {
  const t = Math.max(0, Math.min(4, level));
  const i = Math.min(3, Math.floor(t));
  const f = t - i;
  const a = hexToRgb(RISK_COLORS[i]);
  const b = hexToRgb(RISK_COLORS[i + 1]);
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
