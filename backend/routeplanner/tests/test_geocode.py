"""Place search: Photon first, Open-Meteo as fallback (no network)."""

from unittest import mock

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from routeplanner.errors import UpstreamError
from routeplanner.providers import geocode


def resp(payload):
    r = mock.Mock()
    r.raise_for_status.return_value = None
    r.json.return_value = payload
    return r


PHOTON = {"features": [{"geometry": {"coordinates": [-87.63, 41.88]}, "properties": {"name": "Chicago", "state": "Illinois", "country": "United States"}}]}
OPEN_METEO = {"results": [{"name": "Chicago", "admin1": "Illinois", "country": "United States", "latitude": 41.85, "longitude": -87.65}]}


class GeocodeFallbackTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_uses_photon_when_it_works(self):
        with mock.patch.object(geocode._session, "get", return_value=resp(PHOTON)) as get:
            out = geocode.search("chicago")
        self.assertEqual(out, [{"label": "Chicago, Illinois, United States", "lat": 41.88, "lng": -87.63}])
        self.assertEqual(get.call_count, 1)

    def test_falls_back_to_open_meteo_and_skips_photon_afterwards(self):
        calls = []

        def fake_get(url, **kw):
            calls.append(url)
            if "photon" in url:
                raise requests.ConnectTimeout()
            return resp(OPEN_METEO)

        with mock.patch.object(geocode._session, "get", side_effect=fake_get):
            first = geocode.search("chicago")
            second = geocode.search("denver")  # different query: not cached, Photon should be skipped
        self.assertEqual(first, [{"label": "Chicago, Illinois, United States", "lat": 41.85, "lng": -87.65}])
        self.assertEqual(second, first)  # same mocked payload
        self.assertEqual(sum("photon" in u for u in calls), 1)
        self.assertEqual(sum("open-meteo" in u for u in calls), 2)

    def test_error_when_both_fail(self):
        with mock.patch.object(geocode._session, "get", side_effect=requests.ConnectionError()):
            with self.assertRaises(UpstreamError):
                geocode.search("chicago")

    @override_settings(GEOCODER_FALLBACK_URL="")
    def test_fallback_can_be_disabled(self):
        with mock.patch.object(geocode._session, "get", side_effect=requests.ConnectionError()) as get:
            with self.assertRaises(UpstreamError):
                geocode.search("chicago")
        self.assertEqual(get.call_count, 1)
