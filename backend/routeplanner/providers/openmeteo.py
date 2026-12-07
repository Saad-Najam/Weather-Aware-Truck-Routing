"""Hourly weather from Open-Meteo (free, no API key).

We request hourly wind speed (mph), rain + showers (in) and snowfall (in). Hourly
precipitation is the sum over the preceding hour, i.e. already an in/hr rate.
Everything is in UTC so it lines up with the UTC ETAs the planner computes.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import requests
from django.conf import settings
from django.core.cache import cache

from ..errors import UpstreamError
from ..geo import Coord

_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT

HOURLY_VARS = "wind_speed_10m,rain,showers,snowfall"
CHUNK_SIZE = 50  # locations per HTTP request
RATE_LIMIT_MESSAGE = "The free weather service rate limit was reached. Please wait about a minute and try again."
MAX_FORECAST_DAYS = 15  # Open-Meteo serves up to 16 days; stay one day inside


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    time: datetime  # forecast hour actually used (UTC)
    beyond_horizon: bool  # requested time is outside the forecast we could fetch


class HourlySeries:
    """Hourly values for one location; `at()` returns the nearest forecast hour."""

    def __init__(self, start: datetime, wind: list[float], rain: list[float], snow: list[float]):
        self.start = start
        self.wind, self.rain, self.snow = wind, rain, snow

    def at(self, when: datetime) -> Weather:
        idx = round((when - self.start).total_seconds() / 3600)
        clamped = max(0, min(len(self.wind) - 1, idx))
        return Weather(
            wind_mph=self.wind[clamped],
            rain_in_hr=self.rain[clamped],
            snow_in_hr=self.snow[clamped],
            time=self.start + timedelta(hours=clamped),
            beyond_horizon=clamped != idx,
        )


def forecast_horizon_end() -> date:
    return datetime.now(timezone.utc).date() + timedelta(days=MAX_FORECAST_DAYS)


# Snap to 0.1 deg (~7 mi), finer than the forecast models' own grid. Neighbouring checkpoints and
# overlapping routes then share one lookup, which matters because the free tier counts every
# location in a multi-location request as a call (600/min, 5,000/hour, 10,000/day).
def _round_point(p: Coord) -> Coord:
    return round(p[0], 1), round(p[1], 1)


def fetch_series(points: list[Coord], start: datetime, end: datetime) -> dict[Coord, HourlySeries]:
    """Hourly series for each (rounded) point covering at least [start, end] (UTC).

    Windows are aligned to whole UTC days so repeated requests share cache entries.
    Returns a dict keyed by the *rounded* point; use `lookup_key()` to find a point's key.
    """
    first_day = start.astimezone(timezone.utc).date()
    last_day = min(end.astimezone(timezone.utc).date(), forecast_horizon_end())
    last_day = max(last_day, first_day)
    window = (first_day.isoformat(), last_day.isoformat())
    day0 = datetime(first_day.year, first_day.month, first_day.day, tzinfo=timezone.utc)

    unique = list(dict.fromkeys(_round_point(p) for p in points))
    result: dict[Coord, HourlySeries] = {}
    missing: list[Coord] = []
    for p in unique:
        cached = cache.get(f"wx:{p[0]}:{p[1]}:{window[0]}:{window[1]}")
        if cached is None:
            missing.append(p)
        else:
            result[p] = HourlySeries(day0, *cached)

    chunks = [missing[i : i + CHUNK_SIZE] for i in range(0, len(missing), CHUNK_SIZE)]
    if chunks:
        with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
            for chunk, payload in zip(chunks, pool.map(lambda c: _fetch_chunk(c, window), chunks)):
                for p, series in zip(chunk, payload):
                    cache.set(f"wx:{p[0]}:{p[1]}:{window[0]}:{window[1]}", series, settings.WEATHER_CACHE_TTL)
                    result[p] = HourlySeries(day0, *series)
    return result


def lookup_key(point: Coord) -> Coord:
    return _round_point(point)


def _fetch_chunk(chunk: list[Coord], window: tuple[str, str]) -> list[tuple[list[float], list[float], list[float]]]:
    params = {
        "latitude": ",".join(str(p[0]) for p in chunk),
        "longitude": ",".join(str(p[1]) for p in chunk),
        "hourly": HOURLY_VARS,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_date": window[0],
        "end_date": window[1],
    }
    last_error: UpstreamError | None = None
    for attempt in range(2):
        try:
            resp = _session.get(settings.WEATHER_URL, params=params, timeout=settings.UPSTREAM_TIMEOUT)
        except requests.RequestException as exc:
            last_error = UpstreamError("Weather service unavailable.")
            last_error.__cause__ = exc
        else:
            if resp.status_code == 429:
                # A per-minute quota cannot be outwaited by a short retry; tell the user instead.
                raise UpstreamError(RATE_LIMIT_MESSAGE)
            if resp.status_code == 400:
                reason = resp.json().get("reason", "bad request") if resp.content else "bad request"
                raise UpstreamError(f"Weather service rejected the request: {reason}")
            if resp.status_code >= 500:
                last_error = UpstreamError(f"Weather service error (HTTP {resp.status_code}).")
            else:
                try:
                    data = resp.json()
                    break
                except ValueError:
                    last_error = UpstreamError("Weather service returned an invalid response.")
        time.sleep(1.0)
    else:
        raise last_error or UpstreamError("Weather service unavailable.")

    entries = data if isinstance(data, list) else [data]
    out = []
    for entry in entries:
        h = entry["hourly"]
        wind = [v or 0.0 for v in h["wind_speed_10m"]]
        rain = [(r or 0.0) + (s or 0.0) for r, s in zip(h["rain"], h["showers"])]
        snow = [v or 0.0 for v in h["snowfall"]]
        out.append((wind, rain, snow))
    return out
