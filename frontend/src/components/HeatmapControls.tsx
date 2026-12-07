import { useEffect, useMemo, useState } from "react";
import { formatTime } from "../lib/format";
import { RISK_COLORS, RISK_LABELS } from "../lib/risk";
import type { HeatMetric, HeatmapResponse } from "../types";

export type HeatStatus = "idle" | "loading" | "ready" | "error";

interface Props {
  data: HeatmapResponse | null;
  status: HeatStatus;
  error: string | null;
  hour: number;
  onHour: (h: number) => void;
  metric: HeatMetric;
  onMetric: (m: HeatMetric) => void;
  visible: boolean;
  onVisible: (v: boolean) => void;
  tripHours: number | null; // duration of the selected route, to mark the "on the road" window
}

const METRICS: { id: HeatMetric; label: string }[] = [
  { id: "overall", label: "Overall" },
  { id: "wind", label: "Wind" },
  { id: "rain", label: "Rain" },
  { id: "snow", label: "Snow" },
];
const PLAY_INTERVAL_MS = 450;

export function HeatmapControls({ data, status, error, hour, onHour, metric, onMetric, visible, onVisible, tripHours }: Props) {
  const [playing, setPlaying] = useState(false);
  const maxHour = data?.hours ?? 48;

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => onHour(hour >= maxHour ? 0 : hour + 1), PLAY_INTERVAL_MS);
    return () => clearInterval(id);
  }, [playing, hour, maxHour, onHour]);

  // Worst level anywhere in the corridor for every hour, shown as a strip behind the slider.
  const peaks = useMemo(() => {
    if (!data) return [];
    return Array.from({ length: data.hours + 1 }, (_, h) => data.points.reduce((m, p) => Math.max(m, p[metric][h]), 0));
  }, [data, metric]);

  const stripBackground = useMemo(() => {
    if (!peaks.length) return undefined;
    const step = 100 / peaks.length;
    const stops = peaks.map((lvl, i) => `${RISK_COLORS[lvl]} ${(i * step).toFixed(2)}% ${((i + 1) * step).toFixed(2)}%`);
    return `linear-gradient(to right, ${stops.join(", ")})`;
  }, [peaks]);

  const when = data ? new Date(new Date(data.start_time).getTime() + hour * 3600_000).toISOString() : null;
  const tripPct = tripHours ? Math.min(100, (tripHours / maxHour) * 100) : 0;

  return (
    <section className="heat-panel" aria-label="Weather heatmap">
      <div className="heat-head">
        <label className="switch">
          <input type="checkbox" checked={visible} onChange={(e) => onVisible(e.target.checked)} />
          <span>Weather heatmap</span>
        </label>
        <div className="segmented small" role="radiogroup" aria-label="Heatmap metric">
          {METRICS.map((m) => (
            <button key={m.id} type="button" role="radio" aria-checked={metric === m.id} className={metric === m.id ? "on" : ""} onClick={() => onMetric(m.id)} disabled={!data}>
              {m.label}
            </button>
          ))}
        </div>
      </div>

      {status === "loading" && (
        <div className="heat-status">
          <span className="spinner small" /> Loading 48-hour forecast along the corridor…
        </div>
      )}
      {status === "error" && <div className="heat-status error">Heatmap unavailable: {error}</div>}
      {status === "idle" && <div className="heat-status muted">Plan a trip to see the forecast heatmap.</div>}

      {data && (
        <>
          <div className="heat-time">
            <button type="button" className="icon-btn" onClick={() => setPlaying((p) => !p)} aria-label={playing ? "Pause" : "Play forecast"} title={playing ? "Pause" : "Play"}>
              {playing ? "❚❚" : "▶"}
            </button>
            <div className="heat-when">
              <strong>{when && formatTime(when)}</strong>
              <span className="muted small">{hour === 0 ? "at departure" : `+${hour}h after departure`}</span>
            </div>
            <div className="heat-peak small">
              Corridor peak: <span className="dot" style={{ background: RISK_COLORS[peaks[hour] ?? 0] }} /> {RISK_LABELS[peaks[hour] ?? 0]}
            </div>
          </div>

          <div className="slider-wrap">
            <div className="strip" style={{ background: stripBackground }} aria-hidden />
            {tripHours ? <div className="trip-window" style={{ width: `${tripPct}%` }} title="Time on the road for the selected route" aria-hidden /> : null}
            <input
              type="range"
              min={0}
              max={maxHour}
              step={1}
              value={hour}
              onChange={(e) => {
                setPlaying(false);
                onHour(Number(e.target.value));
              }}
              aria-label="Forecast hour after departure"
              aria-valuetext={when ? formatTime(when) : undefined}
            />
          </div>
          <div className="slider-scale small muted">
            {[0, 12, 24, 36, 48].map((h) => (
              <span key={h}>+{h}h</span>
            ))}
          </div>
        </>
      )}

      <div className="legend" aria-label="Risk legend">
        {RISK_LABELS.map((l, i) => (
          <span key={l}>
            <i style={{ background: RISK_COLORS[i] }} />
            {l}
          </span>
        ))}
      </div>
    </section>
  );
}
