import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { CheckpointTable } from "./components/CheckpointTable";
import { HeatmapControls, type HeatStatus } from "./components/HeatmapControls";
import { MapView, type Focus } from "./components/MapView";
import { RecommendationBanner } from "./components/RecommendationBanner";
import { RouteCard } from "./components/RouteCard";
import { TripForm } from "./components/TripForm";
import { fetchHeatmap, planTrip } from "./lib/api";
import type { HeatSample } from "./lib/RiskHeatLayer";
import { routeColor } from "./lib/routeColors";
import type { HeatMetric, HeatmapResponse, PlanRequest, PlanResponse } from "./types";

export default function App() {
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [heat, setHeat] = useState<HeatmapResponse | null>(null);
  const [heatStatus, setHeatStatus] = useState<HeatStatus>("idle");
  const [heatError, setHeatError] = useState<string | null>(null);
  const [heatVisible, setHeatVisible] = useState(true);
  const [metric, setMetric] = useState<HeatMetric>("overall");
  const [hour, setHour] = useState(0);
  const deferredHour = useDeferredValue(hour); // keeps the slider thumb responsive while the map repaints

  const planCtl = useRef<AbortController | null>(null);
  const heatCtl = useRef<AbortController | null>(null);

  const run = useCallback(async (req: PlanRequest) => {
    planCtl.current?.abort();
    heatCtl.current?.abort();
    const ctl = new AbortController();
    planCtl.current = ctl;
    setLoading(true);
    setError(null);
    setHeat(null);
    setHeatStatus("idle");
    setFocus(null);
    try {
      const result = await planTrip(req, ctl.signal);
      setPlan(result);
      setSelectedId(result.recommendation.route_id);
      setHour(0);
      setLoading(false);

      // The heatmap is fetched separately so routes show up as soon as they are ready.
      const hctl = new AbortController();
      heatCtl.current = hctl;
      setHeatStatus("loading");
      fetchHeatmap({ points: result.corridor, departure_time: result.departure_time, load_weight_lb: result.load_weight_lb }, hctl.signal)
        .then((data) => {
          setHeat(data);
          setHeatStatus("ready");
        })
        .catch((e: Error) => {
          if (e.name === "AbortError") return;
          setHeatError(e.message);
          setHeatStatus("error");
        });
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      setError((e as Error).message);
      setLoading(false);
    }
  }, []);

  useEffect(() => () => {
    planCtl.current?.abort();
    heatCtl.current?.abort();
  }, []);

  const heatSamples = useMemo<HeatSample[] | null>(() => {
    if (!heat || !heatVisible) return null;
    return heat.points.map((p) => ({ lat: p.lat, lng: p.lng, level: p[metric][deferredHour] }));
  }, [heat, heatVisible, metric, deferredHour]);

  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null;
  const tripHours = selected ? selected.duration_seconds / 3600 : null;
  const ordered = plan ? [...plan.routes].sort((a, b) => a.rank - b.rank) : [];

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <span className="logo" aria-hidden>🚚</span>
          <div>
            <h1>Weather-Aware Truck Routing</h1>
            <p className="muted">Pick the safest route by weather at your ETA, load weight and drive time.</p>
          </div>
        </header>

        <TripForm loading={loading} onSubmit={run} />

        {error && (
          <div className="alert error" role="alert">
            {error}
          </div>
        )}

        {plan && (
          <section className="results" aria-live="polite">
            <RecommendationBanner plan={plan} />
            <div className="route-list">
              {ordered.map((r) => (
                <RouteCard key={r.id} route={r} color={routeColor(plan.routes.indexOf(r))} selected={r.id === selectedId} onSelect={() => setSelectedId(r.id)} />
              ))}
            </div>
            {selected && <CheckpointTable key={selected.id} route={selected} focus={focus} onFocus={setFocus} />}
          </section>
        )}

        <footer className="credits muted small">
          Routing OSRM · Weather Open-Meteo · Places Photon · Map © OpenStreetMap contributors. Advisory only; always follow official road and weather alerts.
        </footer>
      </aside>

      <main className="map-area">
        <MapView
          plan={plan}
          selectedId={selectedId}
          focus={focus}
          heatSamples={heatSamples}
          onSelect={setSelectedId}
          onFocus={setFocus}
          onPopupClosed={(f) => setFocus((cur) => (cur && cur.routeId === f.routeId && cur.index === f.index ? null : cur))}
        />
        <HeatmapControls
          data={heat}
          status={heatStatus}
          error={heatError}
          hour={hour}
          onHour={setHour}
          metric={metric}
          onMetric={setMetric}
          visible={heatVisible}
          onVisible={setHeatVisible}
          tripHours={tripHours}
        />
      </main>
    </div>
  );
}
