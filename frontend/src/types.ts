export interface Place {
  label: string;
  lat: number;
  lng: number;
}

export type RiskKey = "low" | "moderate" | "high" | "severe" | "no_travel";

export interface CheckpointRisk {
  level: number; // 0 Low .. 4 No Travel
  label: string;
  wind: number;
  rain: number;
  snow: number;
  driver: "wind" | "rain" | "snow" | null;
  load_rule: string | null;
}

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lng: number;
  eta: string; // ISO UTC
  span_miles: [number, number];
  weather: { wind_mph: number; rain_in_hr: number; snow_in_hr: number; forecast_time: string };
  risk: CheckpointRisk;
}

export interface Segment {
  risk: number;
  coords: [number, number][];
}

export interface Route {
  id: string;
  label: string;
  tags: string[];
  distance_miles: number;
  duration_seconds: number;
  departure_time: string;
  arrival_time: string;
  rank: number;
  recommended: boolean;
  summary: {
    miles_by_risk: Record<RiskKey, number>;
    avg_risk: number;
    max_risk: RiskKey;
    max_risk_label: string;
    worst_checkpoint_index: number;
  };
  segments: Segment[];
  checkpoints: Checkpoint[];
}

export interface PlanResponse {
  origin: Place;
  destination: Place;
  departure_time: string;
  load_weight_lb: number;
  interval_miles: number;
  routes: Route[];
  recommendation: { route_id: string; ranking: string[]; reason: string; all_routes_blocked: boolean };
  corridor: [number, number][];
  notes: string[];
}

export interface PlanRequest {
  origin: Place;
  destination: Place;
  departure_time: string;
  load_weight_lb: number;
  interval_miles: number;
}

export type HeatMetric = "overall" | "wind" | "rain" | "snow";

export interface HeatPoint {
  lat: number;
  lng: number;
  overall: number[];
  wind: number[];
  rain: number[];
  snow: number[];
}

export interface HeatmapResponse {
  start_time: string;
  hours: number;
  points: HeatPoint[];
}
