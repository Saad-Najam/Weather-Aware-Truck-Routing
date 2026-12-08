"""Place search via Photon (OpenStreetMap data, autocomplete-friendly, no API key)."""

from __future__ import annotations

import logging

import requests
from django.conf import settings
from django.core.cache import cache

from ..errors import UpstreamError

logger = logging.getLogger(__name__)

_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT


def _label(props: dict) -> str:
    parts = []
    street = " ".join(filter(None, [props.get("housenumber"), props.get("street")]))
    for part in (props.get("name"), street, props.get("city") or props.get("county"), props.get("state"), props.get("country")):
        if part and part not in parts:
            parts.append(part)
    return ", ".join(parts)


PHOTON_DOWN_KEY = "geocode:photon-down"
PHOTON_COOLDOWN = 300  # seconds to skip Photon after it fails, so autocomplete doesn't wait on it every keystroke


def _search_photon(query: str, limit: int) -> list[dict]:
    resp = _session.get(
        settings.GEOCODER_URL,
        params={"q": query, "limit": limit, "lang": "en"},
        timeout=settings.GEOCODER_TIMEOUT,
    )
    resp.raise_for_status()
    results = []
    for f in resp.json().get("features", []):
        lng, lat = f["geometry"]["coordinates"]
        label = _label(f.get("properties", {}))
        if label:
            results.append({"label": label, "lat": lat, "lng": lng})
    return results


def _search_open_meteo(query: str, limit: int) -> list[dict]:
    """Open-Meteo's geocoder: keyless and reliable, but matches place names (cities, towns), not street addresses."""
    resp = _session.get(
        settings.GEOCODER_FALLBACK_URL,
        params={"name": query, "count": limit, "language": "en", "format": "json"},
        timeout=settings.GEOCODER_TIMEOUT,
    )
    resp.raise_for_status()
    results = []
    for r in resp.json().get("results", []):
        label = ", ".join(dict.fromkeys(filter(None, [r.get("name"), r.get("admin1"), r.get("country")])))
        if label:
            results.append({"label": label, "lat": r["latitude"], "lng": r["longitude"]})
    return results


def search(query: str, limit: int = 5) -> list[dict]:
    query = " ".join(query.split())
    key = f"geocode:{query.lower()}:{limit}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    results = None
    if not cache.get(PHOTON_DOWN_KEY):
        try:
            results = _search_photon(query, limit)
        except (requests.RequestException, ValueError, KeyError) as exc:
            logger.warning("Photon geocoder failed: %s: %s", exc.__class__.__name__, exc)
            cache.set(PHOTON_DOWN_KEY, True, PHOTON_COOLDOWN)
    if results is None:
        if not settings.GEOCODER_FALLBACK_URL:
            raise UpstreamError("Place search is temporarily unavailable.")
        try:
            results = _search_open_meteo(query, limit)
        except (requests.RequestException, ValueError, KeyError) as exc:
            logger.warning("Fallback geocoder failed: %s: %s", exc.__class__.__name__, exc)
            raise UpstreamError("Place search is temporarily unavailable.") from exc

    cache.set(key, results, settings.GEOCODE_CACHE_TTL)
    return results
