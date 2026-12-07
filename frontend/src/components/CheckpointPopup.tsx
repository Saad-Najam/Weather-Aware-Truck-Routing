import { formatMiles, formatTime } from "../lib/format";
import type { Checkpoint, Route } from "../types";
import { RiskChip } from "./RiskChip";

export function CheckpointPopup({ route, checkpoint: c }: { route: Route; checkpoint: Checkpoint }) {
  const { risk, weather } = c;
  const last = c.index === route.checkpoints.length - 1;
  const title = c.index === 0 ? "Origin" : last ? "Destination" : `Mile ${Math.round(c.mile)}`;
  return (
    <div className="cp-popup">
      <div className="cp-popup-head">
        <strong>{title}</strong>
        <span className="muted">
          {route.label} · {formatMiles(c.mile)}
        </span>
      </div>
      <div className="cp-popup-eta">
        ETA <strong>{formatTime(c.eta)}</strong>
      </div>
      <table className="cp-popup-table">
        <tbody>
          <tr>
            <td>Wind</td>
            <td>{weather.wind_mph} mph</td>
            <td>
              <RiskChip level={risk.wind} compact />
            </td>
          </tr>
          <tr>
            <td>Rain</td>
            <td>{weather.rain_in_hr.toFixed(2)} in/hr</td>
            <td>
              <RiskChip level={risk.rain} compact />
            </td>
          </tr>
          <tr>
            <td>Snow</td>
            <td>{weather.snow_in_hr.toFixed(1)} in/hr</td>
            <td>
              <RiskChip level={risk.snow} compact />
            </td>
          </tr>
        </tbody>
      </table>
      <div className="cp-popup-overall">
        Overall <RiskChip level={risk.level} />
      </div>
      {risk.driver && <div className="muted small">Set by {risk.driver}.</div>}
      {risk.load_rule && <div className="cp-popup-rule">Load rule: {risk.load_rule}</div>}
      <div className="muted small">Forecast hour used: {formatTime(weather.forecast_time, false)}</div>
    </div>
  );
}
