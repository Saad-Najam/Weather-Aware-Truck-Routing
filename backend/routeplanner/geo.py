"""Small geometry helpers. All coordinates are (lat, lng) in degrees, distances in miles."""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass

EARTH_RADIUS_MILES = 3958.7613
Coord = tuple[float, float]


def haversine_miles(a: Coord, b: Coord) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def bearing_degrees(a: Coord, b: Coord) -> float:
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlon = math.radians(b[1] - a[1])
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def destination_point(origin: Coord, bearing_deg: float, miles: float) -> Coord:
    """Point reached travelling `miles` from `origin` on an initial bearing (great circle)."""
    lat1, lon1 = math.radians(origin[0]), math.radians(origin[1])
    brg = math.radians(bearing_deg)
    d = miles / EARTH_RADIUS_MILES
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(brg))
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(d) * math.cos(lat1), math.cos(d) - math.sin(lat1) * math.sin(lat2)
    )
    return math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180


def lerp(a: Coord, b: Coord, t: float) -> Coord:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


@dataclass
class Track:
    """A polyline with cumulative distance (miles) and elapsed time (seconds) at every vertex."""

    coords: list[Coord]
    miles: list[float]
    seconds: list[float]

    @property
    def total_miles(self) -> float:
        return self.miles[-1]

    @property
    def total_seconds(self) -> float:
        return self.seconds[-1]

    def _locate(self, mile: float) -> tuple[int, float]:
        """Index of the segment containing `mile` and the fraction along it."""
        mile = min(max(mile, 0.0), self.total_miles)
        i = min(bisect_right(self.miles, mile) - 1, len(self.coords) - 2)
        i = max(i, 0)
        span = self.miles[i + 1] - self.miles[i]
        return i, 0.0 if span <= 0 else (mile - self.miles[i]) / span

    def point_at(self, mile: float) -> Coord:
        i, f = self._locate(mile)
        return lerp(self.coords[i], self.coords[i + 1], f)

    def seconds_at(self, mile: float) -> float:
        i, f = self._locate(mile)
        return self.seconds[i] + (self.seconds[i + 1] - self.seconds[i]) * f

    def slice(self, start_mile: float, end_mile: float) -> list[Coord]:
        """Vertices between two mile marks, including interpolated end points."""
        start_mile = max(0.0, start_mile)
        end_mile = min(self.total_miles, end_mile)
        out = [self.point_at(start_mile)]
        lo = bisect_right(self.miles, start_mile)
        hi = bisect_right(self.miles, end_mile)
        out.extend(self.coords[lo:hi])
        out.append(self.point_at(end_mile))
        return out


def build_track(
    coords: list[Coord],
    seg_meters: list[float] | None,
    seg_seconds: list[float] | None,
    total_meters: float,
    total_seconds: float,
    max_speed_mph: float | None = None,
) -> Track:
    """Cumulative distance/time along a route.

    Distances come from the geometry (haversine), rescaled so the total matches the
    router's reported distance. Per-segment durations (OSRM annotations) are used when
    they line up with the geometry, otherwise time is spread proportionally to distance.
    If `max_speed_mph` is set, each segment is slowed to no faster than that, since
    the car profile otherwise assumes car speeds.
    """
    n = len(coords)
    raw = [0.0]
    for i in range(1, n):
        raw.append(raw[-1] + haversine_miles(coords[i - 1], coords[i]))
    geo_total = raw[-1] or 1e-9
    total_miles = total_meters / 1609.344
    scale = total_miles / geo_total
    miles = [m * scale for m in raw]

    usable = seg_seconds is not None and len(seg_seconds) == n - 1 and sum(seg_seconds) > 0
    if usable:
        k = total_seconds / sum(seg_seconds)  # type: ignore[arg-type]
        durations = [s * k for s in seg_seconds]  # type: ignore[union-attr]
    else:
        durations = [(miles[i + 1] - miles[i]) / total_miles * total_seconds for i in range(n - 1)]

    if max_speed_mph:
        floor_per_mile = 3600.0 / max_speed_mph
        durations = [max(d, (miles[i + 1] - miles[i]) * floor_per_mile) for i, d in enumerate(durations)]

    seconds = [0.0]
    for d in durations:
        seconds.append(seconds[-1] + d)
    return Track(coords=list(coords), miles=miles, seconds=seconds)


def simplify(coords: list[Coord], tolerance_deg: float) -> list[Coord]:
    """Douglas-Peucker (iterative) in degree space; fine for display-only geometry."""
    n = len(coords)
    if n < 3:
        return list(coords)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_deg * tolerance_deg
    while stack:
        lo, hi = stack.pop()
        ay, ax = coords[lo]
        by, bx = coords[hi]
        dy, dx = by - ay, bx - ax
        seg2 = dx * dx + dy * dy
        best, best_i = -1.0, -1
        for i in range(lo + 1, hi):
            py, px = coords[i]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d2 = (px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2
            if d2 > best:
                best, best_i = d2, i
        if best > tol2:
            keep[best_i] = True
            stack.append((lo, best_i))
            stack.append((best_i, hi))
    return [c for c, k in zip(coords, keep) if k]


class PolylineIndex:
    """Grid index over a densely sampled polyline for fast 'is this point near the line?' checks."""

    CELL_DEG = 0.02  # ~1.4 mi

    def __init__(self, track: Track, spacing_miles: float = 0.5):
        self.cells: set[tuple[int, int]] = set()
        mile = 0.0
        while mile <= track.total_miles:
            self._add(track.point_at(mile))
            mile += spacing_miles
        self._add(track.point_at(track.total_miles))

    def _cell(self, p: Coord) -> tuple[int, int]:
        return int(math.floor(p[0] / self.CELL_DEG)), int(math.floor(p[1] / self.CELL_DEG))

    def _add(self, p: Coord) -> None:
        self.cells.add(self._cell(p))

    def near(self, p: Coord) -> bool:
        cy, cx = self._cell(p)
        return any((cy + dy, cx + dx) in self.cells for dy in (-1, 0, 1) for dx in (-1, 0, 1))


def overlap_fraction(track: Track, other: PolylineIndex, spacing_miles: float = 2.0) -> float:
    """Share of `track` (sampled every `spacing_miles`) lying within ~1-2 miles of `other`."""
    total = track.total_miles
    if total <= 0:
        return 1.0
    samples = max(2, int(total / spacing_miles) + 1)
    hits = sum(other.near(track.point_at(total * i / (samples - 1))) for i in range(samples))
    return hits / samples
