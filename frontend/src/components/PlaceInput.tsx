import { useEffect, useId, useRef, useState } from "react";
import { useDebounced } from "../hooks/useDebounced";
import { geocode } from "../lib/api";
import type { Place } from "../types";

interface Props {
  label: string;
  text: string;
  place: Place | null;
  onText: (text: string) => void;
  onPlace: (place: Place | null) => void;
  placeholder: string;
}

/** Autocomplete over the geocoding proxy: debounced, cancellable, keyboard accessible. */
export function PlaceInput({ label, text, place, onText, onPlace, placeholder }: Props) {
  const id = useId();
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [loading, setLoading] = useState(false);
  const debounced = useDebounced(text.trim(), 300);
  const wrapper = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Nothing to search for once a suggestion has been picked, or for very short input.
    if (place || debounced.length < 3) {
      setResults([]);
      return;
    }
    const ctl = new AbortController();
    setLoading(true);
    geocode(debounced, ctl.signal)
      .then((r) => {
        setResults(r);
        setActive(-1);
      })
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setResults([]);
      })
      .finally(() => !ctl.signal.aborted && setLoading(false));
    return () => ctl.abort();
  }, [debounced, place]);

  useEffect(() => {
    const close = (e: MouseEvent) => !wrapper.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const pick = (p: Place) => {
    onText(p.label);
    onPlace(p);
    setOpen(false);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!open || !results.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i <= 0 ? results.length - 1 : i - 1));
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      pick(results[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div className="field place-field" ref={wrapper}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        autoComplete="off"
        role="combobox"
        aria-expanded={open && results.length > 0}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        placeholder={placeholder}
        value={text}
        className={place ? "resolved" : ""}
        onChange={(e) => {
          onText(e.target.value);
          onPlace(null);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
      />
      {loading && <span className="spinner small" aria-label="Searching" />}
      {open && results.length > 0 && (
        <ul className="suggestions" role="listbox" id={`${id}-list`}>
          {results.map((r, i) => (
            <li key={`${r.lat},${r.lng}`} role="option" aria-selected={i === active} className={i === active ? "active" : ""} onMouseDown={() => pick(r)}>
              {r.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
