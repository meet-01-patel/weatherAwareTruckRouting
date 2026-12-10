# Weather-Aware Truck Routing

This app helps a truck driver pick the safest of up to three routes. For each route it:

1. Samples checkpoints every 10, 25 or 50 miles.
2. Works out when the truck reaches each checkpoint (its ETA).
3. Looks up the hourly forecast for that place and time.
4. Applies the wind, rain and snow risk rules plus the load-weight rules.
5. Ranks the routes with the spec's priority rules.

A second endpoint pre-computes a 0–48 hour weather-risk heatmap along the trip corridor, so the map's time slider can scrub through it without further API calls.

![Chicago → Denver: three ranked routes, risk-coloured checkpoints and the 48-hour corridor heatmap](docs/screenshot.png)

| Part | Stack |
| --- | --- |
| Backend: risk engine, routing and sampling, weather, both endpoints, 718 tests | Django 5.2 + DRF, httpx (async) |
| Frontend: form with autocomplete, map, route cards, heatmap with 0–48 h slider | React 19 + TypeScript, Vite, Tailwind v4, MapLibre GL via react-map-gl, TanStack Query |
| Deploy config | Render blueprint for the API (`render.yaml`), Vercel for the frontend (`frontend/vercel.json`) |

## Quick start

```bash
# API (terminal 1)
cd backend
virtualenv .venv && source .venv/bin/activate   # or: python3 -m venv .venv
pip install -r requirements-dev.txt
python manage.py runserver                      # http://localhost:8000/api/health/

# Web app (terminal 2)
cd frontend
npm install
npm run dev                                     # http://localhost:5173
```

No API keys are needed. Optionally add `MAPBOX_TOKEN` to `backend/.env` for Mapbox routing and geocoding.

## Architecture

```
POST /api/routes/analyze/
  geocoding.py   origin/destination → lat/lon         (Mapbox Geocoding v6, or Photon)
  directions.py  up to 3 routes + per-segment timing  (Mapbox Directions, or OSRM)
  sampler.py     checkpoints every N miles + ETA
  weather.py     hourly forecast at each checkpoint   (Open-Meteo, batched + cached)
  risk_engine.py risk level per checkpoint → route summary → ranking
  analysis.py    runs the steps above in order

POST /api/weather/corridor-heatmap/
  corridor.py    grid around the routes → 49 hourly frames of risk intensity

React app
  1. POST /routes/analyze/            → draw routes, checkpoints, cards right away
  2. POST /weather/corridor-heatmap/  → with each route's `corridor`; the slider then animates locally
```

The code lives in `backend/routing/services/`. Views are thin; all business logic is in plain Python that is unit-tested. Outbound calls are async (`httpx.AsyncClient`), so lookups run concurrently: origin and destination geocoding, the detour requests, and the weather batches.

## Backend

```bash
cd backend && source .venv/bin/activate
cp .env.example .env          # optional: add MAPBOX_TOKEN
pytest                        # 718 tests, no network access
```

Without a `MAPBOX_TOKEN` the app uses the free OSRM (routing) and Photon (geocoding) servers. No API key is needed for anything, including Open-Meteo.

### Configuration (`backend/.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `MAPBOX_TOKEN` | *(empty)* | Turns on Mapbox Directions and Geocoding |
| `ROUTING_PROVIDER` | `auto` | `auto` uses Mapbox when a token is set; `osrm` always uses OSRM and Photon |
| `DJANGO_SECRET_KEY` | dev key | Set this in production |
| `DJANGO_DEBUG` | `true` | |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,…` | The Vite dev server; in production, the Vercel URL |
| `CORS_ALLOWED_ORIGIN_REGEXES` | *(empty)* | Optional, e.g. for Vercel preview URLs |
| `ANALYSIS_THROTTLE_RATE` | `30/min` | Per-IP limit on the two heavy endpoints, to protect upstream API quotas |

## API

### `POST /api/routes/analyze/`

```json
{
  "origin": "Chicago, IL",
  "destination": "Denver, CO",
  "departure_time": "2026-12-11T08:00:00Z",
  "load_weight_lbs": 45000,
  "sample_interval_miles": 25
}
```

- `origin` and `destination` can also be `{"label", "lat", "lon"}` objects, as returned by autocomplete. Geocoding is then skipped.
- `departure_time` must be between 1 hour ago and 10 days ahead, to stay within the forecast horizon.
- `sample_interval_miles` must be 10, 25 or 50.

The response lists the routes sorted by rank (abbreviated):

```json
{
  "origin": {"label": "Chicago, Illinois, United States", "lat": 41.8756, "lon": -87.6244},
  "routing_provider": "osrm",
  "routes": [{
    "id": "route-a", "name": "Route A", "via": "I 80", "rank": 1, "recommended": true,
    "ranking_reason": "Fewest Severe/No Travel miles (0.0 vs 42.5).",
    "summary": {
      "distance_miles": 1004.4, "duration_seconds": 63960, "arrival_time": "…",
      "severe_miles": 0.0, "no_travel_miles": 0.0, "high_miles": 12.5, "avg_risk": 1.06,
      "max_risk": 3, "max_risk_label": "High",
      "risk_breakdown": {"low": 966.9, "moderate": 25.0, "high": 12.5, "severe": 0.0, "no_travel": 0.0}
    },
    "checkpoints": [{
      "index": 5, "lat": 41.7418, "lon": -89.8829, "distance_miles": 125, "segment_miles": 25.0,
      "eta": "2026-12-11T10:23:42Z",
      "weather": {"forecast_hour": "…", "wind_mph": 38.2, "wind_gust_mph": 51.0, "rain_in": 0.0, "snow_in": 0.0, "temp_f": 30.1},
      "risk": {"level": 4, "label": "Severe",
               "factors": {"wind": 3, "rain": 1, "snow": 1, "load_override": 4},
               "reasons": ["Wind 38 mph (High)", "Wind 38 mph with 45,000 lb load → Severe"]}
    }],
    "geometry": {"type": "LineString", "coordinates": [[-87.62, 41.87], "…"]},
    "risk_segments": {"type": "FeatureCollection", "features": ["one LineString per checkpoint, with risk_level"]},
    "corridor": [[-87.62, 41.87], "… route points every 5 miles, to post to the heatmap endpoint"]
  }]
}
```

### `POST /api/weather/corridor-heatmap/`

```json
{ "corridors": [[[-87.62, 41.87], "…"]], "departure_time": "2026-12-11T08:00:00Z", "load_weight_lbs": 45000, "hours": 48 }
```

You can send `bbox: [minLon, minLat, maxLon, maxLat]` instead of `corridors`. The response has the following fields:

- `points`: the `[lon, lat]` grid.
- `hour_times`: 49 timestamps, hour 0 being the departure rounded down to the UTC hour.
- `intensity[hour][point]`: risk intensity from 0 to 1.
- `peak_level[hour]`: the worst risk level on the grid at that hour.

### Other endpoints

- `GET /api/geocode/autocomplete/?q=chic` returns `{"results": [{"label", "lat", "lon"}]}`.
- `GET /api/health/` returns the active routing provider.

Errors come back as `{"detail", "code"}`:
- 400 for validation errors or a location that can't be found (`location_not_found`).
- 422 when no drivable route exists (`no_route`).
- 502 when a third-party API fails (`upstream_error`).

## Risk logic

### Weather thresholds

Each checkpoint gets the worst of its wind, rain and snow levels.

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
| --- | --- | --- | --- |
| 1 Low | < 25 | < 0.10 | < 0.5 |
| 2 Moderate | 25 – <35 | 0.10 – 0.25 | 0.5 – 1.0 |
| 3 High | 35 – <45 | >0.25 – 0.50 | >1.0 – 2.0 |
| 4 Severe | 45 – <55 | >0.50 – 1.00 | >2.0 – 3.0 |
| 5 No Travel | ≥ 55 | > 1.00 | > 3.0 |

The spec's ranges share their end points, so the boundaries need a rule. This one follows the spec's own wording at the extremes:
- **Wind:** the spec says `>= 55`, so every wind band includes its lower edge.
- **Rain and snow:** the spec says `> 1.00` and `> 3.0`, so every band includes its upper edge. For example, exactly 0.25 in/hr of rain is Moderate.

Every boundary is covered by a unit test.

### Load-weight overrides

These only ever raise the level:
- Wind ≥ 55 mph is No Travel at any weight.
- Wind 45–54 mph with a load over 30,000 lb is No Travel.
- Wind 35–44 mph with a load over 40,000 lb is Severe.

### Miles per checkpoint

Each checkpoint stands for the road from the midpoint with the previous checkpoint to the midpoint with the next one. The per-level mileage therefore always adds up to the route length.
- `severe_miles` counts Severe plus No Travel miles.
- `avg_risk` is a distance-weighted average of the risk levels.

### Ranking

Routes are sorted by this key, in order:
1. Whether the route has any No Travel miles. Routes without them always come first.
2. `severe_miles`.
3. `high_miles`.
4. `avg_risk`.
5. Travel time.

Miles are rounded to 0.1 and the average to 0.01, so float noise can't decide a ranking. `ranking_reason` names the criterion that separated the winner from the runner-up.

## Weather and routing details

### Open-Meteo forecast

- **Variables:** `wind_speed_10m`, `wind_gusts_10m`, `rain`, `showers`, `snowfall`, `temperature_2m`.
- **Rain:** `rain + showers`, so thunderstorms count.
- **Units:** whatever `hourly_units` reports is converted to mph, inches and °F.
- **Gusts** are displayed but not scored, because the spec says wind speed.

### Value at a checkpoint's ETA

- **Wind** is an instantaneous value, so it comes from the nearest hour.
- **Rain and snow** are totals for the hour ending at each timestamp. They come from the hour bucket that contains the ETA.

### Batching and caching

- Checkpoints are snapped to a 0.1° grid (about 11 km) and deduplicated.
- Up to 100 locations go in one request, with several requests in flight at once.
- Results are cached for 30 minutes. The analysis and the heatmap for the same trip share cache entries.

### Alternative routes

Mapbox (`alternatives=true`) or OSRM (`alternatives=3`) often return fewer than 3 routes. In that case, more are requested through via points offset to either side of the main route's midpoint. A candidate is dropped if:
- 85% or more of it overlaps an existing route, or
- it is more than 1.4× the main route's length.

When the via point sits off the natural road, the router often drives up to it and straight back. That out-and-back spur is trimmed from the geometry, distance and timing before the candidate is considered.

### Heatmap

- **Grid:** points within 25 miles of any route, on a lattice that lines up with the weather grid.
- **Size cap:** the spacing coarsens until there are at most 300 points, because Open-Meteo bills every location as an API call.
- **Live example:** Chicago → Denver gives about 190 points, a 58 KB response, about 1.1 s with an empty cache and 0.16 s when cached.

## Frontend

```bash
cd frontend
cp .env.example .env.local    # VITE_API_BASE_URL, defaults to http://localhost:8000/api
npm run dev                   # dev server
npm run lint && npm run build # type-check, lint (incl. React Compiler rules), production build
```

### What's on screen

- **Trip form:**
  - Origin and destination with debounced autocomplete. Picking a suggestion sends coordinates, so the backend skips geocoding.
  - Departure time, in local time.
  - Load weight, with a hint about which wind overrides apply at that weight.
  - Checkpoint interval: 10, 25 or 50 mi.
  - Example trips.
- **Route cards**, ranked:
  - Badges for the recommended and fastest routes.
  - Distance, drive time, arrival and average risk.
  - A risk strip along the route from origin to destination.
  - Severe/No Travel, High and Moderate miles.
  - A callout explaining the recommendation. It changes tone when even the best route has Severe or No Travel miles.
- **Map (MapLibre, OpenFreeMap basemap, no key):**
  - The selected route is coloured by checkpoint risk; the other routes are dashed and clickable.
  - Checkpoint dots show a popup on hover and pin it on click. The popup has ETA, wind and gusts, rain, snow, temperature, and the reasons for the level, including load overrides.
  - Origin and destination markers, a legend and a heatmap toggle.
- **0–48 h forecast slider:**
  - Play/pause, speeds of 0.5–4×, and reset.
  - A strip showing the worst risk on the corridor for each hour.
  - The selected route's time on the road, and a truck marker showing where the truck is at the chosen hour.
  - The timeline starts at the exact departure time. Heatmap frames sit on whole UTC hours, so they are interpolated at the sub-hour offset.
- **Loading, empty and error states:**
  - Skeleton cards and a map overlay while analysing.
  - The heatmap loads after the routes are already on screen, and can be retried if it fails.
  - API errors are shown as readable messages, and the form validates its fields.
  - On phones, the map sits above the panel.

### Map and heatmap performance

- **The playhead lives outside React.** A tiny store with a `requestAnimationFrame` loop drives it through `useSyncExternalStore`. Each tick re-renders only the heatmap layer, the truck marker and the slider; the sidebar and the route layers never re-render during playback.
- **Every frame is built on the client.** The API sends all 49 hourly frames at once (about 190–300 points each). Each animation frame blends the two neighbouring hours linearly and pushes about 190 point features to one GeoJSON source, which costs about 0.03 ms. The slider makes no network requests.
- **The WebGL heatmap kernel scales with zoom.** Its radius is about twice the grid spacing in pixels, so neighbouring points overlap and density tracks risk intensity. Its colour ramp uses the same 1–5 scale as the routes, and it is drawn under the basemap labels.
- **Static data is memoised.** That covers the GeoJSON for routes and checkpoints and the layer styles. Route geometry is simplified on the server, which keeps the payload around 220 KB for three 1,000-mile routes.
- **Measured** with Chrome tracing on the production build: about 1.7 ms of React and app work per playback tick, well inside a 16.7 ms frame.
- **Code splitting:** MapLibre (~320 kB gzipped) and the other vendor code ship as separately cached chunks.
- **MapLibre worker fix:** MapLibre 6 loads its web worker from next to its own module file, which bundlers don't copy. `src/lib/maplibreSetup.ts` imports the worker with `?url` and calls `setWorkerUrl()`. It also passes the same module to react-map-gl as `mapLib`. Without this, the map never loads in either dev or production builds.

### Layout

```
frontend/src/
  App.tsx                     page layout, analysis mutation, heatmap query
  components/
    RouteForm.tsx, PlaceInput.tsx            trip form + autocomplete combobox
    RouteResults.tsx, RouteSummaryCard.tsx   recommendation callout + ranked cards
    MapView.tsx                              map, route/checkpoint layers, heatmap, truck marker, popups
    ForecastSlider.tsx                       0–48 h timeline with play/pause
    CheckpointPopup.tsx, MapLegend.tsx, RiskBadge.tsx, RiskRules.tsx
  lib/   forecastClock.ts (playhead store), heatmap.ts (frames + styling), mapLayers.ts,
         risk.ts (colours), truck.ts (position at time), geo.ts, format.ts, maplibreSetup.ts
  services/api.ts             typed API client + error messages
```

## Deploying

Both halves can run on Vercel, as two projects from this repository.

**API (Vercel):**

1. **Add New → Project**, choose this repository and set the **Root Directory** to `backend`. Vercel detects Django from `manage.py` and serves `config.wsgi`.
2. Set the environment variables:
   - `DJANGO_SECRET_KEY`: a random string, e.g. from `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.
   - `CORS_ALLOWED_ORIGINS`: the frontend's URL.
   - `MAPBOX_TOKEN`: optional.
3. Check `https://<api>.vercel.app/api/health/`.

On Vercel and Render, `DEBUG` defaults to off. The settings also trust the hostnames the platform reports (`VERCEL_PROJECT_PRODUCTION_URL`, `VERCEL_BRANCH_URL`, `VERCEL_URL`, `RENDER_EXTERNAL_HOSTNAME`), so a custom domain is the only one you need to add to `DJANGO_ALLOWED_HOSTS`.

**API (Render), as an alternative:** choose **New → Blueprint**, pick this repository, and set `CORS_ALLOWED_ORIGINS`. `render.yaml` handles the rest. The free plan sleeps when idle, so the first request after a pause can take about 30–60 s.

**Frontend (Vercel):**

1. Import the repository again with the **Root Directory** set to `frontend`.
2. Set `VITE_API_BASE_URL` to the API URL plus `/api`.
3. Redeploy whenever you change it, because Vite bakes it in at build time.

## Known limitations

- **Travel times assume a car.** Mapbox has no truck profile, and OSRM's demo server is car-only. Trucks drive slower, and hours-of-service rest breaks aren't modelled.
- **Weather is sampled at about 11 km resolution, at checkpoints only.** A narrow storm cell between two 50-mile checkpoints can be missed. Use 10-mile sampling for more detail.
- **OSRM doesn't return road names** without turn-by-turn steps, so `via` is empty when OSRM is the provider.
- **The map needs WebGL2** (MapLibre 5+). If the browser withholds it, the map area explains how to fix it, and the rest of the app keeps working. Chrome withholds WebGL after its GPU process crashes, until the browser is restarted. A WebGL context lost mid-session gets the same treatment.
- **The public OSRM, Photon and Open-Meteo servers are rate-limited.** That's why the backend caches results and throttles its heavy endpoints.

## How the boilerplate was created

```bash
# backend
mkdir backend && cd backend
virtualenv .venv && source .venv/bin/activate
pip install "django>=5.2,<5.3" djangorestframework django-cors-headers httpx python-dotenv pytest pytest-django respx
django-admin startproject config .
python manage.py startapp routing

# frontend
npm create vite@latest frontend -- --template react-ts
cd frontend && npm install
npm install maplibre-gl react-map-gl @tanstack/react-query axios date-fns lucide-react
npm install -D tailwindcss @tailwindcss/vite
```
