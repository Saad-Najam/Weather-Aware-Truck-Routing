"""Place search via Photon (OpenStreetMap data, autocomplete-friendly, no API key)."""

from __future__ import annotations

import requests
from django.conf import settings
from django.core.cache import cache

from ..errors import UpstreamError

_session = requests.Session()
_session.headers["User-Agent"] = settings.HTTP_USER_AGENT


def _label(props: dict) -> str:
    parts = []
    street = " ".join(filter(None, [props.get("housenumber"), props.get("street")]))
    for part in (props.get("name"), street, props.get("city") or props.get("county"), props.get("state"), props.get("country")):
        if part and part not in parts:
            parts.append(part)
    return ", ".join(parts)


def search(query: str, limit: int = 5) -> list[dict]:
    query = " ".join(query.split())
    key = f"geocode:{query.lower()}:{limit}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    try:
        resp = _session.get(
            settings.GEOCODER_URL,
            params={"q": query, "limit": limit, "lang": "en"},
            timeout=settings.UPSTREAM_TIMEOUT,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except (requests.RequestException, ValueError) as exc:
        raise UpstreamError("Place search is temporarily unavailable.") from exc

    results = []
    for f in features:
        lng, lat = f["geometry"]["coordinates"]
        label = _label(f.get("properties", {}))
        if label:
            results.append({"label": label, "lat": lat, "lng": lng})
    cache.set(key, results, settings.GEOCODE_CACHE_TTL)
    return results
