# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver pick the **safest route** for a trip, based on
**weather at the time the truck actually gets there**, **load weight**, and **travel time**.

Enter an origin, destination, departure time and load weight. The app generates three routes, samples
the forecast along each one at the truck's ETA, classifies the risk with the supplied thresholds and
load rules, recommends a route, and shows everything on a map with a 0–48 h weather heatmap.

> **Live app:** _add your hosted URL here_ &nbsp;·&nbsp; **Walkthrough:** _add your Loom link here_

## What it does (mapped to the brief)

| Requirement | Where / how |
|---|---|
| Origin, destination, departure, load weight | `TripForm` (place autocomplete, datetime, lb) |
| 3 route options from a routing API | OSRM, plus via-point detours when OSRM returns fewer than 3 (`backend/routeplanner/routes.py`) |
| Weather every 10 / 25 / 50 mi at the **ETA** | Interval selector; ETA per checkpoint from per-segment route durations (`geo.build_track`, `planner.plan_trip`) |
| Risk from the provided rules | `backend/routeplanner/risk.py` — one pure module, fully unit tested |
| Recommended route (risk vs. time) | `backend/routeplanner/recommend.py` — lexicographic ranking + a plain-English reason |
| All routes, checkpoints, risk, ETAs, summaries on a map | `MapView`, `RouteCard`, `CheckpointTable`, checkpoint popups |
| Weather heatmap along the corridor, 0–48 h slider | `RiskHeatLayer` canvas layer + `HeatmapControls` (the slider never hits the network) |

## Architecture

```
React (Vite, TS, react-leaflet)  ──/api──▶  Django + DRF  ──▶  OSRM        (routes, per-segment durations)
        single page, no state lib                │          ├─▶ Open-Meteo  (hourly wind / rain / snow, no key)
                                                 │          └─▶ Photon      (place autocomplete)
                                  Django also serves the built React app (WhiteNoise): one deployable
```

No API keys are needed. Django keeps all rules server-side; the browser only renders levels it receives.

```
backend/routeplanner/
  risk.py        threshold + load-rule classification (pure)
  recommend.py   checkpoint spans, per-route summary, ranking, explanation (pure)
  geo.py         haversine, track (cumulative miles/seconds), resampling, simplification, overlap
  routes.py      builds 3 distinct routes
  planner.py     orchestration: routes → checkpoints → weather at ETA → risk → ranking; heatmap corridor
  providers/     osrm.py · openmeteo.py · geocode.py   (thin HTTP clients, cached)
  tests/         48 tests (risk boundaries, ranking, geometry, weather client, API with mocked providers)
frontend/src/
  components/    TripForm, PlaceInput, MapView, RouteCard, CheckpointTable, HeatmapControls, …
  lib/           api client, RiskHeatLayer (canvas), formatting, colours
```

## How the logic works

### Risk classification (`risk.py`)

Per checkpoint, wind / rain / snow are classified and the **worst of the three** is the checkpoint's risk.

The brief's table has gaps and overlaps at its edges (wind "25–34" then "35–44"; rain "0.10–0.25" then
"0.25–0.50"). Forecast values are continuous, so **lower bounds are inclusive** and cut-offs are `<`:

| | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | < 35 | < 45 | < 55 | ≥ 55 |
| Rain (in/hr) | < 0.10 | < 0.25 | < 0.50 | ≤ 1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | < 1.0 | < 2.0 | ≤ 3.0 | > 3.0 |

Rain/snow top edges follow the brief literally ("> 1.00", "> 3.0" are No Travel, so exactly 1.00 / 3.0 is Severe).

Load rules use strict `>` as written and apply to wind; they only ever *raise* a level:
≥ 55 mph → No Travel for any load · 45–54 mph with > 30,000 lb → No Travel · 35–44 mph with > 40,000 lb → Severe.
So 50 mph at exactly 30,000 lb stays Severe, and 40 mph at exactly 40,000 lb stays High (both covered by tests).
Rain is `rain + showers`; wind is sustained 10 m wind speed (not gusts).

### ETAs and weather sampling

* Checkpoints are placed at mile 0, every 10 / 25 / 50 mi, and the destination (a regular mark within a quarter-interval of the end is dropped so the last two aren't stacked).
* OSRM returns per-segment distance and duration; cumulative time along the geometry gives each checkpoint's ETA, so a slow city stretch delays later checkpoints realistically (not a constant average speed).
* OSRM only has a car profile, so each segment is capped at **65 mph** (`TRUCK_MAX_SPEED_MPH`) to avoid optimistic truck ETAs.
* `ETA = departure + elapsed`; the weather used is the **nearest forecast hour** to that ETA (Open-Meteo hourly data, UTC end to end). Browser time is converted with `new Date(value).toISOString()`.
* Weather is fetched in batches for all checkpoints of all routes at once (coordinates snapped to 0.1° ≈ 7 mi, de-duplicated, cached 30 min).
* The forecast covers ~15 days; later checkpoints use the last available hour and the UI says so.

### Recommendation (`recommend.py`)

Each checkpoint owns the stretch of road halfway to its neighbours (spans tile the whole route exactly), which gives
**miles per risk level** and a **distance-weighted average risk** (0 = Low … 4 = No Travel). Routes are ranked lexicographically:

1. **No Travel miles** — not in the brief's list, but a route you can't drive must lose to one you can
2. Severe miles → 3. High miles → 4. Average risk → 5. Travel time

Miles are rounded to whole miles and average risk to 0.1 *before* comparing; otherwise raw floats would never tie
and "shortest travel time" could never decide anything. The reason shown in the UI names the first criterion that
separated the winner from the runner-up and how much slower it is than the fastest route. If even the best route
crosses No Travel weather, the banner says to consider delaying departure.

### Three routes

OSRM's `alternatives` often returns only one or two routes on long trips. Missing routes are generated through "via" points pushed
sideways (±15–30 % of the straight-line distance) from the middle of the main route, requested in small parallel waves. A candidate is kept only if
it is geometrically distinct (< 85 % overlap in both directions) and ≤ 1.6× the fastest duration. If fewer than three distinct routes exist, the app
returns what it has and says so, rather than faking a route.

### Heatmap

* The server builds a **corridor** of sample points along all routes plus sideways offsets of ±18 mi (de-duplicated, ≤ 200 points) and returns **all 49 hours** (departure + 0…48 h) in one response. The slider only swaps which hour is drawn — no network on scrub.
* Same `assess()` function and load rules as the checkpoints, so heatmap colours always agree with checkpoint colours. The overlay can show Overall / Wind / Rain / Snow.
* `RiskHeatLayer` is a custom canvas layer. `leaflet.heat` *adds* intensities, so several overlapping Low points would paint as High; this layer computes a Gaussian-weighted **average level** on a low-res grid and upsamples it with smoothing (roughly 100 k simple operations per redraw, cheap enough to run on every slider tick). Slider updates use `useDeferredValue` so the thumb never lags.
* A strip behind the slider shows the corridor's worst level for every hour; a bar marks the hours the selected route spends on the road. Play steps through the forecast.
* The slider is **hours after your departure time**, shown as absolute local times.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/plan/` | `{origin:{lat,lng,label}, destination, departure_time (ISO), load_weight_lb, interval_miles: 10\|25\|50}` → routes, checkpoints, risk, ranking, corridor |
| POST | `/api/heatmap/` | `{points:[[lat,lng]…≤600], departure_time, load_weight_lb}` → 49-hour risk grid |
| GET | `/api/geocode/?q=` | place autocomplete (Photon, falling back to Open-Meteo geocoding) |
| GET | `/api/health/` | health check |

Errors are `{ "error": "…" }` (upstream problems: 502, no route: 422) or DRF field errors (400). Departure in the past (> 1 h) or beyond ~13 days is rejected.

## Run locally

Requires Python 3.12+ and Node 20+.

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
DJANGO_DEBUG=1 python manage.py runserver                 # Windows PowerShell: $env:DJANGO_DEBUG=1

# frontend (second terminal) — dev server proxies /api to Django
cd frontend
npm install
npm run dev                                               # http://localhost:5173
```

One-process production mode: `cd frontend && npm run build` (writes to `backend/frontend_dist`), then run Django and open <http://127.0.0.1:8000>.

### Tests

```bash
cd backend && DJANGO_DEBUG=1 python manage.py test       # 48 tests, no network needed
cd frontend && npm test && npx tsc --noEmit
```

## Deploy

A `Dockerfile` (Node build → Python + gunicorn) and `render.yaml` are included: push to GitHub, then in Render choose
**New → Blueprint** and select the repo. It deploys one service serving both API and UI, with `DJANGO_SECRET_KEY` generated.
### Railway: two services (API + UI) in one project

Both services come from the same GitHub repo; each has its own **Root Directory**.

**1. Backend service**
1. Railway → **New Project → Deploy from GitHub repo** → pick this repo.
2. Service **Settings → Root Directory** = `backend` (uses `backend/Dockerfile` + `backend/railway.json`; health check `/api/health/`).
3. **Variables:** `DJANGO_SECRET_KEY` = long random string, `TRUST_PROXY_SSL` = `1`.
4. **Settings → Networking → Generate Domain** (`RAILWAY_PUBLIC_DOMAIN` is added to `ALLOWED_HOSTS` automatically). Check `https://<api-domain>/api/health/`.

**2. Frontend service**
1. In the same project: **New → GitHub Repo** → same repo. **Settings → Root Directory** = `frontend` (uses `frontend/Dockerfile`, nginx).
2. **Variables:** `VITE_API_URL` = `https://<api-domain>` (no trailing slash). It is baked in at build time, so redeploy after changing it.
3. **Generate Domain** for this service too.

**3. Connect them:** on the backend service add `CORS_ALLOWED_ORIGINS` = `https://<frontend-domain>` (comma-separate several) and let it redeploy.

Tip: `https://${{Backend.RAILWAY_PUBLIC_DOMAIN}}` style references work in Railway variables, e.g. `VITE_API_URL=https://${{backend.RAILWAY_PUBLIC_DOMAIN}}` (use your service's actual name).

### Single-service deploy (Render, or one Railway service from the repo root)

For any other host: set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` (and `TRUST_PROXY_SSL=1` behind a TLS proxy) and run the container.
See `.env.example` for optional settings (e.g. self-hosted `OSRM_BASE_URL`).

## Assumptions and limitations

* The public OSRM demo server, Open-Meteo free tier and Photon are best-effort services: fine for a demo, and rate limited. Open-Meteo's free tier counts every location as a call (600/min, 5,000/hour, 10,000/day), so a cold trip uses roughly 150–400 calls (checkpoints + heatmap corridor); repeat plans of the same trip are served from cache, and a second brand-new trip within the same minute can hit the limit (the UI then says to wait a minute). Responses are cached, and the API has a per-IP throttle (`API_RATE_LIMIT`); for production use self-hosted or commercial equivalents (set `OSRM_BASE_URL` / `WEATHER_URL` / `GEOCODER_URL`). If Photon is slow or unreachable, place search falls back to Open-Meteo's geocoder (place names only, no street addresses) and skips Photon for 5 minutes.
* Routing uses a *car* profile with a truck speed cap; it does not know about truck restrictions (height, weight, hazmat). A truck-aware engine (e.g. OpenRouteService `driving-hgv`) would be the next step.
* ETA assumes continuous driving: no breaks / hours-of-service, no traffic.
* Weather is a point forecast at the checkpoint, treated as representative of its stretch of road; sustained wind speed is used, not gusts.
* The product is advisory; drivers must follow official road and weather alerts.

## Loom walkthrough outline (5–10 min)

1. **Demo (2 min):** Chicago → Denver, 42,000 lb, 25-mi checkpoints → three routes, recommendation banner, risk bars, click a checkpoint (ETA, wind/rain/snow, which rule set the level).
2. **Load rules (1 min):** change load from 20,000 to 45,000 lb and re-run; show wind 45–54 mph flipping Severe → No Travel and the recommendation changing.
3. **Heatmap (1.5 min):** scrub 0–48 h, switch Overall/Wind/Rain/Snow, press Play, note the on-the-road window and peak strip.
4. **Backend logic (3 min):** `risk.py` boundaries + tests, ETA from per-segment durations, span-based miles, ranking order and the rounding rationale.
5. **Engineering choices (1.5 min):** why a custom heat layer, one-shot 49-hour payload, caching/batching of weather calls, single-service deploy.
6. **Limitations / next steps (30 s):** truck-aware routing, HOS, gusts, self-hosted services.
