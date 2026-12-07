"""Routing via an OSRM server (public demo by default, no API key)."""

from __future__ import annotations

from dataclasses import dataclass

import requests
from django.conf import settings

from ..errors import NoRouteError, UpstreamError
from ..geo import Coord

_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT


@dataclass
class RawRoute:
    coords: list[Coord]  # (lat, lng)
    distance_m: float
    duration_s: float
    seg_meters: list[float] | None
    seg_seconds: list[float] | None


def fetch_routes(waypoints: list[Coord], alternatives: bool) -> list[RawRoute]:
    """Driving routes through `waypoints` (lat, lng). With `alternatives`, OSRM may return up to 3."""
    path = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in waypoints)
    params = {
        "alternatives": "3" if alternatives else "false",
        "overview": "full",
        "geometries": "geojson",
        "annotations": "distance,duration",
        "steps": "false",
    }
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}"
    try:
        resp = _session.get(url, params=params, timeout=settings.UPSTREAM_TIMEOUT)
    except requests.RequestException as exc:
        raise UpstreamError(f"Routing service unavailable: {exc.__class__.__name__}") from exc

    if resp.status_code == 429:
        raise UpstreamError("Routing service is rate limiting us; please retry in a moment.")
    try:
        data = resp.json()
    except ValueError as exc:
        raise UpstreamError(f"Routing service returned an invalid response (HTTP {resp.status_code}).") from exc

    code = data.get("code")
    if code in ("NoRoute", "NoSegment"):
        raise NoRouteError("No drivable route found between those locations.")
    if code != "Ok":
        raise UpstreamError(f"Routing service error: {data.get('message') or code or resp.status_code}")

    return [_parse(r) for r in data["routes"]]


def _parse(route: dict) -> RawRoute:
    coords = [(lat, lng) for lng, lat in route["geometry"]["coordinates"]]  # GeoJSON is [lng, lat]
    seg_m: list[float] = []
    seg_s: list[float] = []
    for leg in route["legs"]:
        ann = leg.get("annotation") or {}
        seg_m.extend(ann.get("distance", []))
        seg_s.extend(ann.get("duration", []))
    aligned = len(seg_s) == len(coords) - 1
    return RawRoute(
        coords=coords,
        distance_m=route["distance"],
        duration_s=route["duration"],
        seg_meters=seg_m if aligned else None,
        seg_seconds=seg_s if aligned else None,
    )
