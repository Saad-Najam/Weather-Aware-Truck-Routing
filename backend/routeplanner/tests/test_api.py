"""End-to-end API tests with routing and weather mocked (no network)."""

from datetime import datetime, timedelta, timezone
from unittest import mock

from django.core.cache import cache
from rest_framework.test import APITestCase

from routeplanner.geo import haversine_miles, lerp
from routeplanner.providers.openmeteo import HourlySeries, lookup_key
from routeplanner.providers.osrm import RawRoute

ORIGIN = {"lat": 40.0, "lng": -100.0, "label": "A"}
DEST = {"lat": 40.0, "lng": -94.0, "label": "B"}  # ~318 miles east


def fake_fetch_routes(waypoints, alternatives):
    """A straight polyline through the waypoints at 55 mph, one route only."""
    coords = []
    for a, b in zip(waypoints, waypoints[1:]):
        coords += [lerp(a, b, i / 40) for i in range(41)]
    dist_mi = sum(haversine_miles(a, b) for a, b in zip(coords, coords[1:]))
    return [RawRoute(coords, dist_mi * 1609.344, dist_mi / 55 * 3600, None, None)]


def make_fake_series(wind_by_hour):
    def fake_fetch_series(points, start, end):
        day0 = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
        n = 24 * 4
        wind = [wind_by_hour(h) for h in range(n)]
        zeros = [0.0] * n
        return {lookup_key(p): HourlySeries(day0, wind, zeros, zeros) for p in points}

    return fake_fetch_series


def payload(**over):
    body = {
        "origin": ORIGIN,
        "destination": DEST,
        "departure_time": (datetime.now(timezone.utc) + timedelta(days=1)).replace(minute=0, second=0, microsecond=0).isoformat(),
        "load_weight_lb": 35_000,
        "interval_miles": 25,
    }
    body.update(over)
    return body


@mock.patch("routeplanner.routes.osrm.fetch_routes", side_effect=fake_fetch_routes)
class PlanApiTests(APITestCase):
    def setUp(self):
        cache.clear()

    def post(self, **over):
        with mock.patch("routeplanner.planner.openmeteo.fetch_series", make_fake_series(lambda h: 10.0)):
            return self.client.post("/api/plan/", payload(**over), format="json")

    def test_returns_three_distinct_routes_with_checkpoints(self, _):
        resp = self.post()
        self.assertEqual(resp.status_code, 200, resp.content)
        routes = resp.json()["routes"]
        self.assertEqual(len(routes), 3)
        for r in routes:
            cps = r["checkpoints"]
            self.assertEqual(cps[0]["mile"], 0)
            self.assertAlmostEqual(cps[-1]["mile"], r["distance_miles"], delta=0.1)
            self.assertEqual(cps[0]["eta"], r["departure_time"])
            self.assertEqual(cps[-1]["eta"], r["arrival_time"])
            etas = [c["eta"] for c in cps]
            self.assertEqual(etas, sorted(etas))
            # spans tile the route
            self.assertAlmostEqual(sum(e - s for s, e in (c["span_miles"] for c in cps)), r["distance_miles"], delta=0.5)
            self.assertAlmostEqual(sum(r["summary"]["miles_by_risk"].values()), r["distance_miles"], delta=0.5)
        self.assertEqual(sum(r["recommended"] for r in routes), 1)
        self.assertEqual(sorted(r["rank"] for r in routes), [1, 2, 3])
        self.assertTrue(resp.json()["corridor"])

    def test_checkpoint_spacing_follows_interval(self, _):
        for interval in (10, 25, 50):
            r = self.post(interval_miles=interval).json()["routes"][0]
            marks = [c["mile"] for c in r["checkpoints"]]
            self.assertEqual(marks[1] - marks[0], interval)

    def test_weather_is_sampled_at_eta_not_departure(self, _):
        """Wind is calm until 03:00 UTC two days out, then 50 mph; early checkpoints calm, late ones not."""
        dep = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        # Route is ~5.8 h at 55 mph; wind jumps at hour 3 after departure.
        fake = make_fake_series(lambda h: 50.0 if h >= 3 else 10.0)
        with mock.patch("routeplanner.planner.openmeteo.fetch_series", fake):
            resp = self.client.post("/api/plan/", payload(departure_time=dep.isoformat(), load_weight_lb=20_000), format="json")
        direct = min(resp.json()["routes"], key=lambda r: r["distance_miles"])
        levels = [c["risk"]["level"] for c in direct["checkpoints"]]
        self.assertEqual(levels[0], 0)  # departure: 10 mph
        self.assertEqual(levels[-1], 3)  # arrival: 50 mph, light load -> Severe
        self.assertEqual(direct["checkpoints"][-1]["risk"]["driver"], "wind")

    def test_heavy_load_turns_severe_wind_into_no_travel(self, _):
        dep = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        with mock.patch("routeplanner.planner.openmeteo.fetch_series", make_fake_series(lambda h: 50.0)):
            light = self.client.post("/api/plan/", payload(departure_time=dep.isoformat(), load_weight_lb=20_000), format="json").json()
            heavy = self.client.post("/api/plan/", payload(departure_time=dep.isoformat(), load_weight_lb=45_000), format="json").json()
        self.assertEqual(light["routes"][0]["summary"]["max_risk"], "severe")
        self.assertEqual(heavy["routes"][0]["summary"]["max_risk"], "no_travel")
        self.assertTrue(heavy["recommendation"]["all_routes_blocked"])
        self.assertIn("delaying departure", heavy["recommendation"]["reason"])

    def test_validation_errors(self, _):
        past = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        self.assertEqual(self.post(departure_time=past).status_code, 400)
        self.assertEqual(self.post(interval_miles=7).status_code, 400)
        self.assertEqual(self.post(load_weight_lb=-1).status_code, 400)
        self.assertEqual(self.post(destination=ORIGIN).status_code, 400)
        self.assertEqual(self.post(origin={"lat": 99, "lng": 0}).status_code, 400)


class HeatmapApiTests(APITestCase):
    def test_returns_49_hours_per_point_and_uses_load_rules(self):
        dep = (datetime.now(timezone.utc) + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
        body = {"points": [[40.0, -100.0], [40.1, -99.0]], "departure_time": dep.isoformat(), "load_weight_lb": 45_000}
        with mock.patch("routeplanner.planner.openmeteo.fetch_series", make_fake_series(lambda h: 40.0)):
            resp = self.client.post("/api/heatmap/", body, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["points"]), 2)
        self.assertEqual(len(data["points"][0]["overall"]), 49)
        self.assertEqual(set(data["points"][0]["overall"]), {3})  # 40 mph + >40k lb => Severe

    def test_rejects_too_many_points(self):
        dep = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        body = {"points": [[40.0, -100.0]] * 601, "departure_time": dep, "load_weight_lb": 1}
        self.assertEqual(self.client.post("/api/heatmap/", body, format="json").status_code, 400)


class MiscApiTests(APITestCase):
    def test_health(self):
        self.assertEqual(self.client.get("/api/health/").json(), {"status": "ok"})

    def test_geocode_short_query_returns_empty(self):
        self.assertEqual(self.client.get("/api/geocode/?q=a").json(), {"results": []})
