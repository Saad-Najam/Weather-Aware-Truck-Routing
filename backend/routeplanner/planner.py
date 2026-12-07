"""Orchestration: routes -> checkpoints -> weather at ETA -> risk -> recommendation."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from .geo import Coord, Track, bearing_degrees, destination_point, simplify
from .providers import openmeteo
from .recommend import Candidate, checkpoint_spans, explain, rank, summarize
from .risk import Risk, assess
from .routes import get_route_options

ROUTE_LABELS = "ABCDEFG"
DISPLAY_SIMPLIFY_DEG = 0.0006  # ~65 m; only affects drawn geometry, never distances
HEAT_OFFSETS_MILES = (-18, 0, 18)  # sideways spread of heatmap samples around each route
HEAT_CELL_DEG = 0.25  # dedupe heatmap samples closer than ~15 mi
HEAT_MAX_POINTS = 200  # every point is a weather API call on the free tier; keep a trip well under quota
HEAT_HOURS = 48


def checkpoint_miles(total_miles: float, interval: float) -> list[float]:
    """Mile marks: origin, every `interval` miles, destination.

    A regular mark that would land within a quarter-interval of the destination is
    dropped so the last two checkpoints are not nearly on top of each other.
    """
    marks = [0.0]
    k = 1
    while k * interval < total_miles - 0.25 * interval:
        marks.append(k * interval)
        k += 1
    marks.append(total_miles)
    return marks


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _round_coords(coords: list[Coord]) -> list[list[float]]:
    return [[round(lat, 5), round(lng, 5)] for lat, lng in coords]


def plan_trip(origin: dict, destination: dict, departure: datetime, load_lb: int, interval: int) -> dict:
    options, notes = get_route_options((origin["lat"], origin["lng"]), (destination["lat"], destination["lng"]))

    # One weather lookup covering every checkpoint of every route.
    marks_per_route = [checkpoint_miles(o.distance_miles, interval) for o in options]
    points = [o.track.point_at(m) for o, marks in zip(options, marks_per_route) for m in marks]
    latest_arrival = departure + timedelta(seconds=max(o.duration_seconds for o in options))
    series = openmeteo.fetch_series(points, departure, latest_arrival)

    routes, candidates = [], []
    beyond_horizon = False
    fastest = min(options, key=lambda o: o.duration_seconds)
    shortest = min(options, key=lambda o: o.distance_miles)

    for i, (opt, marks) in enumerate(zip(options, marks_per_route)):
        track = opt.track
        spans = checkpoint_spans(marks, track.total_miles)
        checkpoints, assessments = [], []
        for idx, (mile, (span_start, span_end)) in enumerate(zip(marks, spans)):
            lat, lng = track.point_at(mile)
            eta = departure + timedelta(seconds=track.seconds_at(mile))
            wx = series[openmeteo.lookup_key((lat, lng))].at(eta)
            beyond_horizon |= wx.beyond_horizon
            a = assess(wx.wind_mph, wx.rain_in_hr, wx.snow_in_hr, load_lb)
            assessments.append(a)
            checkpoints.append(
                {
                    "index": idx,
                    "mile": round(mile, 1),
                    "lat": round(lat, 5),
                    "lng": round(lng, 5),
                    "eta": _iso(eta),
                    "span_miles": [round(span_start, 1), round(span_end, 1)],
                    "weather": {
                        "wind_mph": round(wx.wind_mph, 1),
                        "rain_in_hr": round(wx.rain_in_hr, 3),
                        "snow_in_hr": round(wx.snow_in_hr, 2),
                        "forecast_time": _iso(wx.time),
                    },
                    "risk": {
                        "level": int(a.level),
                        "label": a.level.label,
                        "wind": int(a.wind),
                        "rain": int(a.rain),
                        "snow": int(a.snow),
                        "driver": a.driver,
                        "load_rule": a.load_rule,
                    },
                }
            )

        summary = summarize(spans, [a.level for a in assessments])
        route_id, label = f"route-{i + 1}", f"Route {ROUTE_LABELS[i]}"
        tags = []
        if opt is fastest:
            tags.append("Fastest")
        if opt is shortest:
            tags.append("Shortest")
        candidates.append(Candidate(route_id, label, summary, opt.duration_seconds))
        routes.append(
            {
                "id": route_id,
                "label": label,
                "tags": tags,
                "distance_miles": round(opt.distance_miles, 1),
                "duration_seconds": round(opt.duration_seconds),
                "departure_time": _iso(departure),
                "arrival_time": _iso(departure + timedelta(seconds=opt.duration_seconds)),
                "summary": {
                    "miles_by_risk": {lvl.key: round(summary.miles(lvl), 1) for lvl in Risk},
                    "avg_risk": round(summary.avg_risk, 2),
                    "max_risk": summary.max_level.key,
                    "max_risk_label": summary.max_level.label,
                    "worst_checkpoint_index": summary.worst_index,
                },
                "segments": [
                    {
                        "risk": int(a.level),
                        "coords": _round_coords(simplify(track.slice(s, e), DISPLAY_SIMPLIFY_DEG)),
                    }
                    for (s, e), a in zip(spans, assessments)
                ],
                "checkpoints": checkpoints,
            }
        )

    ranked = rank(candidates)
    by_id = {c.id: n for n, c in enumerate(ranked, start=1)}
    for r in routes:
        r["rank"] = by_id[r["id"]]
        r["recommended"] = r["rank"] == 1

    if beyond_horizon:
        notes.append(
            "Part of this trip is beyond the available weather forecast; the last forecast hour was used for those checkpoints."
        )

    return {
        "origin": origin,
        "destination": destination,
        "departure_time": _iso(departure),
        "load_weight_lb": load_lb,
        "interval_miles": interval,
        "routes": routes,
        "recommendation": {
            "route_id": ranked[0].id,
            "ranking": [c.id for c in ranked],
            "reason": explain(ranked),
            "all_routes_blocked": ranked[0].summary.miles(Risk.NO_TRAVEL) >= 0.5,
        },
        "corridor": _round_coords(build_corridor([o.track for o in options])),
        "notes": notes,
    }


def build_corridor(tracks: list[Track]) -> list[Coord]:
    """Weather sample points for the heatmap: a band around every route.

    Points run along each route and are spread sideways by +-18 mi so the map
    shows the trip *corridor*, not just a line. Samples in the same ~10 mi cell
    (e.g. where routes overlap) are merged.
    """
    longest = max(t.total_miles for t in tracks)
    spacing = min(30.0, max(12.0, longest / 30))
    cells: dict[tuple[int, int], Coord] = {}
    for track in tracks:
        mile = 0.0
        while True:
            here = min(mile, track.total_miles)
            p = track.point_at(here)
            heading = bearing_degrees(track.point_at(max(0.0, here - 2)), track.point_at(min(track.total_miles, here + 2)))
            for offset in HEAT_OFFSETS_MILES:
                q = p if offset == 0 else destination_point(p, (heading + (90 if offset > 0 else -90)) % 360, abs(offset))
                cells.setdefault((round(q[0] / HEAT_CELL_DEG), round(q[1] / HEAT_CELL_DEG)), q)
            if mile >= track.total_miles:
                break
            mile += spacing
    points = list(cells.values())
    if len(points) > HEAT_MAX_POINTS:
        stride = math.ceil(len(points) / HEAT_MAX_POINTS)
        points = points[::stride]
    return points


def build_heatmap(points: list[Coord], departure: datetime, load_lb: int, hours: int = HEAT_HOURS) -> dict:
    """Risk level per sample point for each hour 0..`hours` after departure."""
    series = openmeteo.fetch_series(points, departure, departure + timedelta(hours=hours))
    out = []
    for lat, lng in points:
        s = series[openmeteo.lookup_key((lat, lng))]
        overall, wind, rain, snow = [], [], [], []
        for h in range(hours + 1):
            wx = s.at(departure + timedelta(hours=h))
            a = assess(wx.wind_mph, wx.rain_in_hr, wx.snow_in_hr, load_lb)
            overall.append(int(a.level))
            wind.append(int(a.wind))
            rain.append(int(a.rain))
            snow.append(int(a.snow))
        out.append({"lat": lat, "lng": lng, "overall": overall, "wind": wind, "rain": rain, "snow": snow})
    return {"start_time": _iso(departure), "hours": hours, "points": out}
