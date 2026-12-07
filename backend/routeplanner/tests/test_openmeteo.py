from datetime import datetime, timedelta, timezone
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from routeplanner.errors import UpstreamError
from routeplanner.providers import openmeteo


class HourlySeriesTests(SimpleTestCase):
    def setUp(self):
        self.start = datetime(2030, 1, 1, tzinfo=timezone.utc)
        self.series = openmeteo.HourlySeries(self.start, [float(h) for h in range(48)], [0.0] * 48, [0.0] * 48)

    def test_uses_nearest_forecast_hour(self):
        self.assertEqual(self.series.at(self.start + timedelta(hours=5, minutes=20)).wind_mph, 5)
        self.assertEqual(self.series.at(self.start + timedelta(hours=5, minutes=40)).wind_mph, 6)

    def test_flags_times_beyond_the_forecast(self):
        wx = self.series.at(self.start + timedelta(hours=60))
        self.assertTrue(wx.beyond_horizon)
        self.assertEqual(wx.wind_mph, 47)  # clamped to the last hour
        self.assertFalse(self.series.at(self.start + timedelta(hours=10)).beyond_horizon)


class FetchTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.start = datetime.now(timezone.utc) + timedelta(hours=2)

    def test_rate_limit_gives_a_clear_message_without_retrying(self):
        resp = mock.Mock(status_code=429)
        with mock.patch.object(openmeteo._session, "get", return_value=resp) as get:
            with self.assertRaisesMessage(UpstreamError, "wait about a minute"):
                openmeteo.fetch_series([(40.0, -100.0)], self.start, self.start + timedelta(hours=5))
        self.assertEqual(get.call_count, 1)

    def test_nearby_points_share_one_lookup_and_results_are_cached(self):
        n = 24 * 3
        payload = [{"hourly": {"wind_speed_10m": [5.0] * n, "rain": [0.0] * n, "showers": [0.0] * n, "snowfall": [0.0] * n}}]
        resp = mock.Mock(status_code=429 - 229, content=b"x")
        resp.json.return_value = payload
        pts = [(40.01, -100.02), (40.04, -100.04)]  # both snap to (40.0, -100.0)
        with mock.patch.object(openmeteo._session, "get", return_value=resp) as get:
            first = openmeteo.fetch_series(pts, self.start, self.start + timedelta(hours=5))
            openmeteo.fetch_series(pts, self.start, self.start + timedelta(hours=5))
        self.assertEqual(len(first), 1)
        self.assertEqual(get.call_count, 1)  # one location, second call served from cache
        self.assertEqual(get.call_args.kwargs["params"]["latitude"], "40.0")
