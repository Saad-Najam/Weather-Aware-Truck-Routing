import { useState } from "react";
import { geocode } from "../lib/api";
import { defaultDeparture } from "../lib/format";
import type { PlanRequest, Place } from "../types";
import { PlaceInput } from "./PlaceInput";

const INTERVALS = [10, 25, 50];
const EXAMPLE = {
  origin: { label: "Chicago, Illinois, United States", lat: 41.8755616, lng: -87.6244212 },
  destination: { label: "Denver, Colorado, United States", lat: 39.7392364, lng: -104.984862 },
};

interface Props {
  loading: boolean;
  onSubmit: (req: PlanRequest) => void;
}

export function TripForm({ loading, onSubmit }: Props) {
  const [originText, setOriginText] = useState("");
  const [destText, setDestText] = useState("");
  const [origin, setOrigin] = useState<Place | null>(null);
  const [dest, setDest] = useState<Place | null>(null);
  const [departure, setDeparture] = useState(defaultDeparture);
  const [weight, setWeight] = useState("42000");
  const [interval, setIntervalMiles] = useState(25);
  const [error, setError] = useState<string | null>(null);
  const [resolving, setResolving] = useState(false);

  // If the user typed a place but never picked a suggestion, use the best match.
  const resolve = async (text: string, place: Place | null): Promise<Place> => {
    if (place) return place;
    const found = text.trim() ? (await geocode(text.trim()))[0] : undefined;
    if (!found) throw new Error(text.trim() ? `Could not find "${text.trim()}".` : "Enter an origin and a destination.");
    return found;
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const lb = Number(weight);
    if (!Number.isFinite(lb) || lb < 0 || lb > 200000) return setError("Load weight must be between 0 and 200,000 lb.");
    if (!departure || Number.isNaN(new Date(departure).getTime())) return setError("Choose a departure date and time.");

    setResolving(true);
    try {
      const [o, d] = await Promise.all([resolve(originText, origin), resolve(destText, dest)]);
      setOrigin(o);
      setOriginText(o.label);
      setDest(d);
      setDestText(d.label);
      onSubmit({
        origin: o,
        destination: d,
        // datetime-local has no zone: interpret it in the browser's zone, send UTC.
        departure_time: new Date(departure).toISOString(),
        load_weight_lb: Math.round(lb),
        interval_miles: interval,
      });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setResolving(false);
    }
  };

  const swap = () => {
    setOriginText(destText);
    setDestText(originText);
    setOrigin(dest);
    setDest(origin);
  };

  const fillExample = () => {
    setOrigin(EXAMPLE.origin);
    setOriginText(EXAMPLE.origin.label);
    setDest(EXAMPLE.destination);
    setDestText(EXAMPLE.destination.label);
    setWeight("42000");
    setError(null);
  };

  const busy = loading || resolving;
  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <div className="place-pair">
        <PlaceInput label="Origin" placeholder="City, address or place" text={originText} place={origin} onText={setOriginText} onPlace={setOrigin} />
        <button type="button" className="swap" onClick={swap} title="Swap origin and destination" aria-label="Swap origin and destination">
          ⇅
        </button>
        <PlaceInput label="Destination" placeholder="City, address or place" text={destText} place={dest} onText={setDestText} onPlace={setDest} />
      </div>

      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input id="departure" type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="weight">Load weight (lb)</label>
          <input id="weight" type="number" min={0} max={200000} step={500} inputMode="numeric" value={weight} onChange={(e) => setWeight(e.target.value)} required />
        </div>
      </div>

      <div className="field">
        <span className="label">Weather checkpoint every</span>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint spacing">
          {INTERVALS.map((n) => (
            <button key={n} type="button" role="radio" aria-checked={interval === n} className={interval === n ? "on" : ""} onClick={() => setIntervalMiles(n)}>
              {n} mi
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="alert error" role="alert">
          {error}
        </div>
      )}

      <button className="primary" type="submit" disabled={busy}>
        {busy ? (
          <>
            <span className="spinner" /> Analyzing routes…
          </>
        ) : (
          "Find safest route"
        )}
      </button>
      <button type="button" className="link" onClick={fillExample}>
        Try an example (Chicago → Denver)
      </button>
    </form>
  );
}
