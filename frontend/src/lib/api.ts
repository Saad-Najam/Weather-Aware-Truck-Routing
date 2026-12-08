import type { HeatmapResponse, PlanRequest, PlanResponse, Place } from "../types";

// Empty = same origin (Vite dev proxy, or Django serving the build). Set VITE_API_URL at build time to
// call an API hosted elsewhere, e.g. https://my-api.up.railway.app
const API_BASE = ((import.meta.env.VITE_API_URL as string | undefined) ?? "").trim().replace(/\/+$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(API_BASE + path, init);
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new Error("Could not reach the server. Check your connection and try again.");
  }
  const body = await resp.json().catch(() => null);
  if (!resp.ok) throw new Error(describeError(body, resp.status));
  return body as T;
}

/** Turns the API's `{error}` or DRF's field-error object into one readable sentence. */
function describeError(body: unknown, status: number): string {
  if (body && typeof body === "object") {
    const obj = body as Record<string, unknown>;
    if (typeof obj.error === "string") return obj.error;
    const first = Object.entries(obj)[0];
    if (first) {
      const [field, msgs] = first;
      const text = flatten(msgs);
      return field === "non_field_errors" ? text : `${field.replace(/_/g, " ")}: ${text}`;
    }
  }
  return `Request failed (HTTP ${status}).`;
}

function flatten(v: unknown): string {
  if (Array.isArray(v)) return v.map(flatten).join(" ");
  if (v && typeof v === "object") return Object.values(v).map(flatten).join(" ");
  return String(v);
}

const json = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

export const geocode = (q: string, signal?: AbortSignal) =>
  request<{ results: Place[] }>(`/api/geocode/?q=${encodeURIComponent(q)}`, { signal }).then((r) => r.results);

export const planTrip = (req: PlanRequest, signal?: AbortSignal) =>
  request<PlanResponse>("/api/plan/", json(req, signal));

export const fetchHeatmap = (
  body: { points: [number, number][]; departure_time: string; load_weight_lb: number },
  signal?: AbortSignal,
) => request<HeatmapResponse>("/api/heatmap/", json(body, signal));
