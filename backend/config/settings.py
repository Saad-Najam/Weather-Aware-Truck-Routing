"""Settings. Everything deployment-specific comes from environment variables."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes")


DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("Set DJANGO_SECRET_KEY (or DJANGO_DEBUG=1 for local development).")

ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
if os.environ.get("RAILWAY_PUBLIC_DOMAIN"):  # set automatically by Railway once a domain is generated
    ALLOWED_HOSTS.append(os.environ["RAILWAY_PUBLIC_DOMAIN"])
    ALLOWED_HOSTS.append("healthcheck.railway.app")  # Railway's health probe sends this Host header

if env_bool("TRUST_PROXY_SSL"):  # behind a TLS-terminating proxy (Render, Railway, ...)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Django's default is "same-origin", which strips the Referer header from cross-origin requests. OpenStreetMap's
# tile servers reject requests without a Referer ("403 Access blocked"), so the map would render blank tiles.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "routeplanner",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",  # must sit above anything that can generate a response
    "django.middleware.gzip.GZipMiddleware",  # before WhiteNoise so static assets are compressed too
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Split deployment (frontend and API as separate Railway services): the browser calls the API cross-origin, so list the
# frontend's origin(s), comma separated, e.g. CORS_ALLOWED_ORIGINS=https://my-frontend.up.railway.app
# Not needed when Django serves the built React app itself (same origin).
CORS_ALLOWED_ORIGINS = [o.strip().rstrip("/") for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]
CORS_URLS_REGEX = r"^/api/.*$"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"

# The API is stateless JSON with no cookies/sessions, so no CSRF/auth middleware is needed.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    # Protects the free upstream APIs we proxy; generous enough for interactive use.
    "DEFAULT_THROTTLE_RATES": {"anon": os.environ.get("API_RATE_LIMIT", "120/min")},
}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "routeplanner"}}

# Built React app (copied/built to backend/frontend_dist) is served by WhiteNoise at "/".
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_ROOT = BASE_DIR / "frontend_dist"
WHITENOISE_INDEX_FILE = True

# Third-party services (all keyless; override to point at your own instances).
OSRM_BASE_URL = os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org").rstrip("/")
WEATHER_URL = os.environ.get("WEATHER_URL", "https://api.open-meteo.com/v1/forecast")
GEOCODER_URL = os.environ.get("GEOCODER_URL", "https://photon.komoot.io/api/")
# Fallback when Photon (a free, best-effort server) is slow or unreachable; set empty to disable.
GEOCODER_FALLBACK_URL = os.environ.get("GEOCODER_FALLBACK_URL", "https://geocoding-api.open-meteo.com/v1/search")
GEOCODER_TIMEOUT = float(os.environ.get("GEOCODER_TIMEOUT", "6"))
HTTP_USER_AGENT = os.environ.get("HTTP_USER_AGENT", "weather-aware-truck-routing/1.0")
UPSTREAM_TIMEOUT = float(os.environ.get("UPSTREAM_TIMEOUT", "40"))
WEATHER_CACHE_TTL = int(os.environ.get("WEATHER_CACHE_TTL", "1800"))
ROUTE_CACHE_TTL = int(os.environ.get("ROUTE_CACHE_TTL", "900"))
GEOCODE_CACHE_TTL = int(os.environ.get("GEOCODE_CACHE_TTL", "86400"))
# OSRM only has a car profile; cap per-segment speed so truck ETAs are not optimistic.
TRUCK_MAX_SPEED_MPH = float(os.environ.get("TRUCK_MAX_SPEED_MPH", "65"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
