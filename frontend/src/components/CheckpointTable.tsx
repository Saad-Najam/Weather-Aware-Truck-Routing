import { formatTime } from "../lib/format";
import type { Route } from "../types";
import type { Focus } from "./MapView";
import { RiskChip } from "./RiskChip";

interface Props {
  route: Route;
  focus: Focus | null;
  onFocus: (focus: Focus) => void;
}

export function CheckpointTable({ route, focus, onFocus }: Props) {
  return (
    <details className="checkpoints" open>
      <summary>
        {route.label} checkpoints <span className="muted">({route.checkpoints.length})</span>
      </summary>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mile</th>
              <th>ETA</th>
              <th>Wind</th>
              <th>Rain</th>
              <th>Snow</th>
              <th>Risk</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c) => {
              const active = focus?.routeId === route.id && focus.index === c.index;
              return (
                <tr key={c.index} className={active ? "active" : ""} onClick={() => onFocus({ routeId: route.id, index: c.index })} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onFocus({ routeId: route.id, index: c.index })}>
                  <td>{Math.round(c.mile)}</td>
                  <td>{formatTime(c.eta)}</td>
                  <td>{c.weather.wind_mph}</td>
                  <td>{c.weather.rain_in_hr.toFixed(2)}</td>
                  <td>{c.weather.snow_in_hr.toFixed(1)}</td>
                  <td title={c.risk.load_rule ?? (c.risk.driver ? `Set by ${c.risk.driver}` : undefined)}>
                    <RiskChip level={c.risk.level} compact />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="muted small">Wind mph · rain &amp; snow in/hr at the truck's ETA. Click a row to locate it on the map.</p>
    </details>
  );
}
