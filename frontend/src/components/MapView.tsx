import L from "leaflet";
import { useEffect, useMemo } from "react";
import { CircleMarker, MapContainer, Marker, Pane, Polyline, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import { formatDuration, formatMiles, formatTime } from "../lib/format";
import { RISK_LABELS, riskColor } from "../lib/risk";
import { routeColor } from "../lib/routeColors";
import type { HeatSample } from "../lib/RiskHeatLayer";
import type { PlanResponse, Route } from "../types";
import { CheckpointPopup } from "./CheckpointPopup";
import { HeatLayer } from "./HeatLayer";

export interface Focus {
  routeId: string;
  index: number;
}

interface Props {
  plan: PlanResponse | null;
  selectedId: string | null;
  focus: Focus | null;
  heatSamples: HeatSample[] | null;
  onSelect: (id: string) => void;
  onFocus: (focus: Focus) => void;
  onPopupClosed: (focus: Focus) => void;
}

const pin = (letter: string, cls: string) =>
  L.divIcon({ className: "", html: `<div class="pin ${cls}"><span>${letter}</span></div>`, iconSize: [30, 38], iconAnchor: [15, 36] });
const ORIGIN_ICON = pin("A", "origin");
const DEST_ICON = pin("B", "destination");

function FitToRoutes({ plan }: { plan: PlanResponse | null }) {
  const map = useMap();
  useEffect(() => {
    if (!plan) return;
    const bounds = L.latLngBounds([]);
    for (const r of plan.routes) for (const s of r.segments) for (const c of s.coords) bounds.extend(c);
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [48, 48], animate: true });
  }, [plan, map]);
  return null;
}

function FlyToFocus({ plan, focus }: { plan: PlanResponse | null; focus: Focus | null }) {
  const map = useMap();
  useEffect(() => {
    const cp = plan?.routes.find((r) => r.id === focus?.routeId)?.checkpoints[focus?.index ?? -1];
    if (cp) map.flyTo([cp.lat, cp.lng], Math.max(map.getZoom(), 7), { duration: 0.5 });
  }, [plan, focus, map]);
  return null;
}

function RouteSummaryTooltip({ route }: { route: Route }) {
  const m = route.summary.miles_by_risk;
  return (
    <Tooltip sticky className="route-tooltip">
      <strong>{route.label}</strong>
      {route.recommended && " ★ Recommended"}
      <br />
      {formatDuration(route.duration_seconds)} · {formatMiles(route.distance_miles)} · arrive {formatTime(route.arrival_time, false)}
      <br />
      Severe {Math.round(m.severe)} mi · High {Math.round(m.high)} mi · Avg risk {route.summary.avg_risk.toFixed(2)}
    </Tooltip>
  );
}

function RouteLines({ route, color, selected, onSelect }: { route: Route; color: string; selected: boolean; onSelect: () => void }) {
  const whole = useMemo(() => route.segments.flatMap((s) => s.coords), [route]);
  if (!selected) {
    return (
      <Polyline positions={whole} pathOptions={{ color, weight: 5, opacity: 0.55, lineCap: "round", lineJoin: "round" }} eventHandlers={{ click: onSelect }}>
        <RouteSummaryTooltip route={route} />
      </Polyline>
    );
  }
  return (
    <>
      <Polyline positions={whole} pathOptions={{ color: "#fff", weight: 10, opacity: 0.95, lineCap: "round", lineJoin: "round" }}>
        <RouteSummaryTooltip route={route} />
      </Polyline>
      {route.segments.map((s, i) => (
        <Polyline key={i} positions={s.coords} pathOptions={{ color: riskColor(s.risk), weight: 6, opacity: 1, lineCap: "butt", lineJoin: "round" }} interactive={false} />
      ))}
    </>
  );
}

export function MapView({ plan, selectedId, focus, heatSamples, onSelect, onFocus, onPopupClosed }: Props) {
  const routes = plan?.routes ?? [];
  // Draw the selected route last so it sits on top.
  const ordered = useMemo(() => [...routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId)), [routes, selectedId]);
  // Checkpoint dots use an SVG renderer on purpose. A canvas pane stacked above the route canvas would
  // receive every mouse event (canvas renderers listen on their own element), making the route lines
  // un-hoverable and un-clickable; SVG only captures events over the dots themselves.
  const dotRenderer = useMemo(() => L.svg({ pane: "checkpoints" }), []);
  const focusRoute = routes.find((r) => r.id === focus?.routeId);
  const focusCp = focusRoute?.checkpoints[focus?.index ?? -1];

  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} minZoom={3} preferCanvas className="map" zoomControl>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      {heatSamples && <HeatLayer samples={heatSamples} />}
      <FitToRoutes plan={plan} />
      <FlyToFocus plan={plan} focus={focus} />

      <Pane name="routes" style={{ zIndex: 450 }}>
        {ordered.map((r) => (
          <RouteLines key={r.id} route={r} color={routeColor(routes.indexOf(r))} selected={r.id === selectedId} onSelect={() => onSelect(r.id)} />
        ))}
      </Pane>

      <Pane name="checkpoints" style={{ zIndex: 460 }}>
        {ordered.map((r) => {
          const selected = r.id === selectedId;
          return r.checkpoints.map((c) => (
            <CircleMarker
              key={`${r.id}-${c.index}`}
              center={[c.lat, c.lng]}
              radius={selected ? 6.5 : 4}
              renderer={dotRenderer}
              pathOptions={{ color: "#fff", weight: selected ? 2 : 1, fillColor: riskColor(c.risk.level), fillOpacity: selected ? 1 : 0.8 }}
              eventHandlers={{
                click: () => {
                  if (!selected) onSelect(r.id);
                  onFocus({ routeId: r.id, index: c.index });
                },
              }}
            >
              <Tooltip direction="top" offset={[0, -6]}>
                {r.label} · mile {Math.round(c.mile)} · {formatTime(c.eta)} · {RISK_LABELS[c.risk.level]}
              </Tooltip>
            </CircleMarker>
          ));
        })}
      </Pane>

      {plan && <Marker position={[plan.routes[0].checkpoints[0].lat, plan.routes[0].checkpoints[0].lng]} icon={ORIGIN_ICON} title={plan.origin.label} />}
      {plan && (
        <Marker
          position={[plan.routes[0].checkpoints.at(-1)!.lat, plan.routes[0].checkpoints.at(-1)!.lng]}
          icon={DEST_ICON}
          title={plan.destination.label}
        />
      )}

      {focusRoute && focusCp && (
        <Popup key={`${focusRoute.id}-${focusCp.index}`} position={[focusCp.lat, focusCp.lng]} eventHandlers={{ remove: () => onPopupClosed({ routeId: focusRoute.id, index: focusCp.index }) }}>
          <CheckpointPopup route={focusRoute} checkpoint={focusCp} />
        </Popup>
      )}
    </MapContainer>
  );
}
