import { describe, expect, it } from "vitest";
import { formatDuration, formatMiles, toLocalInputValue } from "./format";
import { blendRiskColor, riskColor, RISK_COLORS } from "./risk";

describe("format", () => {
  it("formats durations", () => {
    expect(formatDuration(45 * 60)).toBe("45m");
    expect(formatDuration(17 * 3600 + 49 * 60)).toBe("17h 49m");
    expect(formatDuration(3600 + 5 * 60)).toBe("1h 05m");
  });
  it("formats miles with grouping", () => {
    expect(formatMiles(1004.6)).toMatch(/^1[,.\s]?005 mi$/);
  });
  it("builds a datetime-local value in local time", () => {
    expect(toLocalInputValue(new Date(2026, 0, 5, 7, 3))).toBe("2026-01-05T07:03");
  });
});

describe("risk colours", () => {
  it("maps levels and clamps out-of-range values", () => {
    expect(riskColor(0)).toBe(RISK_COLORS[0]);
    expect(riskColor(4)).toBe(RISK_COLORS[4]);
    expect(riskColor(9)).toBe(RISK_COLORS[4]);
    expect(riskColor(-3)).toBe(RISK_COLORS[0]);
  });
  it("blends between neighbouring levels", () => {
    const [r1] = blendRiskColor(1);
    const [r2] = blendRiskColor(2);
    const [rMid] = blendRiskColor(1.5);
    expect(rMid).toBeCloseTo((r1 + r2) / 2, 5);
  });
});
