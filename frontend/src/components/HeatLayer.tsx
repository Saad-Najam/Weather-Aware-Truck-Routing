import { useEffect, useRef } from "react";
import { useMap } from "react-leaflet";
import { RiskHeatLayer, type HeatSample } from "../lib/RiskHeatLayer";

/** Mounts the canvas heat layer on the surrounding react-leaflet map and keeps its data in sync. */
export function HeatLayer({ samples }: { samples: HeatSample[] }) {
  const map = useMap();
  const layer = useRef<RiskHeatLayer | null>(null);

  useEffect(() => {
    const l = new RiskHeatLayer(map);
    layer.current = l;
    return () => {
      l.remove();
      layer.current = null;
    };
  }, [map]);

  useEffect(() => {
    layer.current?.setSamples(samples);
  }, [samples]);

  return null;
}
