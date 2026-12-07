"""Produce up to three distinct route options between two points.

OSRM's `alternatives` often yields only one or two routes on long trips, so when
that happens we ask for detours through "via" points pushed sideways from the
middle of the main route, then keep only results that are genuinely different
(low geometric overlap) and not absurdly longer than the fastest route.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from .errors import NoRouteError, PlannerError
from .geo import Coord, PolylineIndex, Track, bearing_degrees, build_track, destination_point, haversine_miles, overlap_fraction
from .providers import osrm

WANTED_ROUTES = 3
DUPLICATE_OVERLAP = 0.85  # both directions overlapping this much => same route
VIA_WAVE_SIZE = 3  # via-point routing requests issued in parallel
MAX_DETOUR_RATIO = 1.6  # reject via-routes longer than 1.6x the shortest-time route
# (position along main route 0..1, sideways offset as a fraction of straight-line distance)
VIA_CANDIDATES = [(0.5, 0.15), (0.5, -0.15), (0.35, 0.22), (0.65, -0.22), (0.5, 0.3), (0.5, -0.3)]


@dataclass
class RouteOption:
    track: Track
    distance_miles: float
    duration_seconds: float


def _to_option(raw: osrm.RawRoute) -> RouteOption:
    track = build_track(
        raw.coords,
        raw.seg_meters,
        raw.seg_seconds,
        raw.distance_m,
        raw.duration_s,
        max_speed_mph=settings.TRUCK_MAX_SPEED_MPH,
    )
    return RouteOption(track, track.total_miles, track.total_seconds)


def _is_distinct(candidate: RouteOption, accepted: list[tuple[RouteOption, PolylineIndex]]) -> bool:
    cand_index = PolylineIndex(candidate.track)
    for existing, existing_index in accepted:
        forward = overlap_fraction(candidate.track, existing_index)
        backward = overlap_fraction(existing.track, cand_index)
        if forward >= DUPLICATE_OVERLAP and backward >= DUPLICATE_OVERLAP:
            return False
    return True


def get_route_options(origin: Coord, destination: Coord) -> tuple[list[RouteOption], list[str]]:
    """Return (routes sorted fastest-first, notes for the UI). Cached briefly per origin/destination,
    so changing departure time or load weight re-plans without re-querying the routing API."""
    key = "routes:{:.4f},{:.4f}:{:.4f},{:.4f}".format(*origin, *destination)
    cached = cache.get(key)
    if cached is None:
        cached = _compute_route_options(origin, destination)
        cache.set(key, cached, settings.ROUTE_CACHE_TTL)
    return cached


def _compute_route_options(origin: Coord, destination: Coord) -> tuple[list[RouteOption], list[str]]:
    notes: list[str] = []
    options = sorted((_to_option(r) for r in osrm.fetch_routes([origin, destination], alternatives=True)), key=lambda o: o.duration_seconds)

    accepted: list[tuple[RouteOption, PolylineIndex]] = []
    for opt in options:
        if _is_distinct(opt, accepted):
            accepted.append((opt, PolylineIndex(opt.track)))

    if len(accepted) < WANTED_ROUTES:
        accepted = _add_via_routes(origin, destination, accepted)

    routes = sorted((o for o, _ in accepted), key=lambda o: o.duration_seconds)[:WANTED_ROUTES]
    if len(routes) < WANTED_ROUTES:
        notes.append(
            f"Only {len(routes)} distinct route{'s' if len(routes) != 1 else ''} could be found between these points."
        )
    return routes, notes


def _add_via_routes(
    origin: Coord, destination: Coord, accepted: list[tuple[RouteOption, PolylineIndex]]
) -> list[tuple[RouteOption, PolylineIndex]]:
    main = accepted[0][0]
    straight = haversine_miles(origin, destination)
    if straight < 1:
        return accepted
    heading = bearing_degrees(origin, destination)
    fastest = main.duration_seconds

    vias: list[Coord] = []
    for position, offset in VIA_CANDIDATES:
        anchor = main.track.point_at(main.track.total_miles * position)
        side = 90 if offset > 0 else -90
        vias.append(destination_point(anchor, (heading + side) % 360, abs(offset) * straight))

    def fetch(via: Coord) -> RouteOption | None:
        try:
            raws = osrm.fetch_routes([origin, via, destination], alternatives=False)
        except PlannerError:
            return None  # an unroutable via point is simply skipped
        return _to_option(raws[0]) if raws else None

    # Query a few via points at a time and stop as soon as we have enough routes;
    # most trips are satisfied by the first wave.
    with ThreadPoolExecutor(max_workers=VIA_WAVE_SIZE) as pool:
        for i in range(0, len(vias), VIA_WAVE_SIZE):
            wave = [c for c in pool.map(fetch, vias[i : i + VIA_WAVE_SIZE]) if c is not None]
            # Least-detoured first keeps the result deterministic.
            for cand in sorted(wave, key=lambda o: o.duration_seconds):
                if len(accepted) >= WANTED_ROUTES:
                    break
                if cand.duration_seconds > fastest * MAX_DETOUR_RATIO:
                    continue
                if _is_distinct(cand, accepted):
                    accepted.append((cand, PolylineIndex(cand.track)))
            if len(accepted) >= WANTED_ROUTES:
                break
    return accepted


__all__ = ["RouteOption", "get_route_options", "NoRouteError"]
