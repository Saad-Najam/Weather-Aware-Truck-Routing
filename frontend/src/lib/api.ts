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

const PHOTON_URL = "https://photon.komoot.io/api/";
const GEOCODE_API_TIMEOUT_MS = 15000; // above the server's own worst case: 6 s per geocoder

/**
 * Place search through our API. If the server fails, is slow, or finds nothing (its backup geocoder only
 * knows place names, not street addresses), ask Photon straight from the browser instead.
 */
export async function geocode(q: string, signal?: AbortSignal): Promise<Place[]> {
  const ctl = new AbortController();
  const abort = () => ctl.abort();
  signal?.addEventListener("abort", abort);
  if (signal?.aborted) abort();
  const timer = setTimeout(abort, GEOCODE_API_TIMEOUT_MS);
  try {
    const r = await request<{ results: Place[] }>(`/api/geocode/?q=${encodeURIComponent(q)}`, { signal: ctl.signal });
    if (r.results.length) return r.results;
    return await searchPhoton(q, signal).catch((err: Error) => {
      if (err.name === "AbortError") throw err;
      return []; // the API did answer: "no matches" is not an outage
    });
  } catch (err) {
    if (signal?.aborted) throw err; // the user kept typing; not a failure
    return searchPhoton(q, signal);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

interface PhotonFeature {
  geometry: { coordinates: [number, number] };
  properties: Partial<Record<"name" | "housenumber" | "street" | "city" | "county" | "state" | "country", string>>;
}

async function searchPhoton(q: string, signal?: AbortSignal): Promise<Place[]> {
  const unavailable = "Place search is temporarily unavailable.";
  const resp = await fetch(`${PHOTON_URL}?q=${encodeURIComponent(q)}&limit=5&lang=en`, { signal }).catch((err: Error) => {
    if (err.name === "AbortError") throw err;
    throw new Error(unavailable);
  });
  if (!resp.ok) throw new Error(unavailable);
  const body = (await resp.json()) as { features?: PhotonFeature[] };
  return (body.features ?? []).flatMap((f) => {
    const p = f.properties;
    const street = [p.housenumber, p.street].filter(Boolean).join(" ");
    const parts = [p.name, street, p.city || p.county, p.state, p.country].filter((x): x is string => !!x);
    const [lng, lat] = f.geometry.coordinates;
    return parts.length ? [{ label: [...new Set(parts)].join(", "), lat, lng }] : [];
  });
}

export const planTrip = (req: PlanRequest, signal?: AbortSignal) =>
  request<PlanResponse>("/api/plan/", json(req, signal));

export const fetchHeatmap = (
  body: { points: [number, number][]; departure_time: string; load_weight_lb: number },
  signal?: AbortSignal,
) => request<HeatmapResponse>("/api/heatmap/", json(body, signal));
