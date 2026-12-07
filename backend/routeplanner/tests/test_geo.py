from django.test import SimpleTestCase

from routeplanner.geo import PolylineIndex, build_track, destination_point, haversine_miles, overlap_fraction, simplify
from routeplanner.planner import checkpoint_miles


class GeoTests(SimpleTestCase):
    def test_haversine_chicago_denver(self):
        self.assertAlmostEqual(haversine_miles((41.8781, -87.6298), (39.7392, -104.9903)), 920, delta=10)

    def test_destination_point_roundtrip(self):
        p = destination_point((40.0, -100.0), 90, 50)
        self.assertAlmostEqual(haversine_miles((40.0, -100.0), p), 50, delta=0.05)

    def test_simplify_drops_collinear_points(self):
        line = [(0, 0), (0.001, 1), (0, 2), (0.0005, 3), (0, 4)]
        self.assertEqual(simplify(line, 0.01), [(0, 0), (0, 4)])
        self.assertEqual(len(simplify(line, 0.0)), 5)


class TrackTests(SimpleTestCase):
    def setUp(self):
        # ~69 miles north-south, 3 segments; middle segment is slow (city), others fast.
        self.coords = [(40.0, -100.0), (40.5, -100.0), (40.7, -100.0), (41.0, -100.0)]
        total_m = haversine_miles(self.coords[0], self.coords[-1]) * 1609.344
        self.track = build_track(self.coords, None, [1800, 3600, 1800], total_m, 7200)

    def test_per_segment_durations_drive_eta(self):
        # half-way through the slow segment => 1800 + 1800 s
        mid_slow = self.track.miles[1] + (self.track.miles[2] - self.track.miles[1]) / 2
        self.assertAlmostEqual(self.track.seconds_at(mid_slow), 3600, delta=1)

    def test_speed_cap_slows_unrealistic_segments(self):
        capped = build_track(self.coords, None, [60, 60, 60], self.track.total_miles * 1609.344, 180, max_speed_mph=65)
        self.assertGreaterEqual(capped.total_seconds, self.track.total_miles / 65 * 3600 - 1)

    def test_fallback_to_proportional_when_annotations_missing(self):
        t = build_track(self.coords, None, None, self.track.total_miles * 1609.344, 3600)
        self.assertAlmostEqual(t.seconds_at(t.total_miles / 2), 1800, delta=1)

    def test_point_at_and_slice_endpoints(self):
        self.assertEqual(self.track.point_at(0), self.coords[0])
        end = self.track.point_at(self.track.total_miles)
        self.assertAlmostEqual(end[0], 41.0, places=4)
        s = self.track.slice(10, 40)
        self.assertAlmostEqual(haversine_miles(s[0], self.track.point_at(10)), 0, places=3)
        self.assertAlmostEqual(haversine_miles(s[-1], self.track.point_at(40)), 0, places=3)

    def test_overlap(self):
        idx = PolylineIndex(self.track)
        self.assertEqual(overlap_fraction(self.track, idx), 1.0)
        other = build_track([(40.0, -99.0), (41.0, -99.0)], None, None, 111 * 1609.344, 3600)
        self.assertLess(overlap_fraction(other, idx), 0.05)


class CheckpointMileTests(SimpleTestCase):
    def test_includes_origin_and_destination(self):
        self.assertEqual(checkpoint_miles(103, 25), [0, 25, 50, 75, 103])  # 100 dropped: too close to the end
        self.assertEqual(checkpoint_miles(110, 25), [0, 25, 50, 75, 100, 110])

    def test_short_trip(self):
        self.assertEqual(checkpoint_miles(8, 25), [0, 8])
