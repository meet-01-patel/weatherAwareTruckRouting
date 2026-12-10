# Weather-Aware Truck Routing (Full Stack Assessment)

## 1. Project Overview

Build a **React + Django** web application that helps a truck driver choose the safest route based on weather conditions, load weight, and travel time.

**Core Philosophy:** Prioritize correctness, clarity, and map/heatmap performance over extra features.

---

## 2. Recommended Tech Stack, Third-Party Libraries & APIs

### Third-Party APIs (Free / Developer-Friendly Tiers)

1. **Routing & Geocoding:**
   * **Mapbox Directions & Geocoding API** *(Recommended for best visuals & alternative routes)*: Supports `alternatives=true` to return up to 3 route options, provides geometry (GeoJSON/polyline), duration, and distance.
   * **Alternative (Free/Open Source):** **OpenRouteService (ORS)** or **OSRM** for routing + **Nominatim** for geocoding.
2. **Weather Data:**
   * **Open-Meteo API** *(Highly Recommended)*: Free, no API key required, supports batch coordinate requests, and provides hourly forecasts (wind speed in mph, rain in inches, snowfall in inches) for 0–48+ hours.
   * **Alternative:** **OpenWeatherMap (One Call API 3.0)** or **WeatherAPI.com**.

### Frontend Libraries (React)

* **Build Tool:** Vite (`react` + `typescript`)
* **Styling:** Tailwind CSS + `lucide-react` (for clean weather/truck icons)
* **Mapping & Heatmap:**
  * **Option A (Best Performance for Heatmaps):** `maplibre-gl` (free, open-source fork of Mapbox) or `mapbox-gl` with `react-map-gl`. Native WebGL rendering handles route polylines, custom checkpoint markers, and smooth 0–48h heatmap layers effortlessly.
  * **Option B (Simpler Setup):** `leaflet` + `react-leaflet` + `leaflet.heat` (for the weather heatmap layer).
* **State & Data Fetching:** `@tanstack/react-query` + `axios`
* **Date/Time:** `date-fns` or `dayjs`

### Backend Libraries (Django)

* **Framework:** `django` + `djangorestframework` (`drf`)
* **CORS:** `django-cors-headers`
* **HTTP Requests:** `httpx` (supports async concurrent weather API calls for faster checkpoint evaluation) or `requests`
* **Geospatial / Geometry Math:**
  * `polyline` (to decode route geometries if needed)
  * `geopy` or `shapely` (to sample checkpoints accurately every 10, 25, or 50 miles along a route polyline)
* **Environment Management:** `python-dotenv`
* **Caching (Optional but great for performance):** Django's built-in `LocMemCache` or `redis` to cache weather/route responses.

---

## 3. Functional Requirements

### User Inputs

* **Origin** (Address / City with autocomplete or geocoding)
* **Destination** (Address / City with autocomplete or geocoding)
* **Departure Date & Time** (ISO datetime picker)
* **Load Weight** (in pounds, `lb`)
* **Checkpoint Sampling Interval** (User-selectable or configurable: `10`, `25`, or `50` miles)

### Core App Capabilities

1. **Generate 3 Route Options:** Fetch up to 3 distinct route alternatives between origin and destination using a routing API.
2. **Checkpoint Sampling & ETA Calculation:**
   * Sample coordinates every `10`, `25`, or `50` miles along each route.
   * Calculate the truck's **Estimated Time of Arrival (ETA)** at each checkpoint based on the departure time and cumulative travel duration to that point.
3. **Weather & Risk Evaluation:**
   * Fetch hourly weather forecasts (wind speed, rain, snow) for each checkpoint at its specific ETA.
   * Apply the **Risk Rules** and **Load Rules** below to classify each checkpoint.
4. **Route Recommendation:**
   * Rank the 3 routes and highlight the recommended route using the exact priority rules below.
5. **Interactive Map Visualization:**
   * Display all 3 routes (color-coded by risk or selection state).
   * Display checkpoints with risk level badges, weather details, and ETAs on hover/click.
   * Display route summary cards (Total Distance, Total Duration, Risk Breakdown, Recommended Badge).
6. **Weather Heatmap with 0–48 Hour Forecast Slider:**
   * Render a smooth weather risk/intensity heatmap along the trip corridor.
   * Include a `0–48 hour` interactive time slider (with play/pause animation) that dynamically updates the heatmap along the corridor without lag.

---

## 4. Risk & Load Rules (Exact Business Logic)

### Weather Thresholds

Classify each checkpoint by taking the **highest (worst)** risk level across Wind, Rain, and Snow:

| Condition | Low (1) | Moderate (2) | High (3) | Severe (4) | No Travel (5) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Wind** | `< 25 mph` | `25–34 mph` | `35–44 mph` | `45–54 mph` | `>= 55 mph` |
| **Rain** | `< 0.10 in/hr` | `0.10–0.25 in/hr` | `0.25–0.50 in/hr` | `0.50–1.00 in/hr` | `> 1.00 in/hr` |
| **Snow** | `< 0.5 in/hr` | `0.5–1.0 in/hr` | `1.0–2.0 in/hr` | `2.0–3.0 in/hr` | `> 3.0 in/hr` |

### Load Weight Rules (Overrides)

Apply these wind + weight overrides on top of the base weather thresholds:

* **Wind `>= 55 mph`** -> `No Travel` (for any load weight)
* **Wind `45–54 mph` AND Load `> 30,000 lb`** -> `No Travel`
* **Wind `35–44 mph` AND Load `> 40,000 lb`** -> `Severe`

### Route Recommendation Priority

Rank the 3 routes in the following strict priority order (preferring routes without `No Travel` segments first):

1. **Fewest `No Travel` / `Severe` miles**
2. **Fewest `High` risk miles**
3. **Lowest average risk score**
4. **Shortest travel time**

---

## 5. Suggested Architecture & API Design

### Directory Structure

```text
weather-truck-routing/
├── backend/                  # Django + DRF
│   ├── config/               # settings.py, urls.py
│   ├── routing/              # Core app
│   │   ├── services/
│   │   │   ├── geocoding.py  # Address -> Lat/Lng
│   │   │   ├── directions.py # Fetch 3 routes
│   │   │   ├── sampler.py    # Sample points every 10/25/50 miles + ETA
│   │   │   ├── weather.py    # Batch fetch weather (Open-Meteo)
│   │   │   └── risk_engine.py# Risk rules, load overrides, route ranking
│   │   ├── views.py
│   │   ├── serializers.py
│   │   └── urls.py
│   └── requirements.txt
└── frontend/                 # React + Vite + Tailwind
    ├── src/
    │   ├── components/
    │   │   ├── RouteForm.tsx        # Origin, Dest, DateTime, Weight, Interval
    │   │   ├── MapView.tsx          # MapLibre/Mapbox + Routes + Markers + Heatmap
    │   │   ├── ForecastSlider.tsx   # 0-48h slider with Play/Pause
    │   │   ├── RouteSummaryCard.tsx # Route metrics & risk breakdown
    │   │   └── CheckpointPopup.tsx  # ETA, Wind, Rain, Snow, Risk level
    │   ├── services/api.ts
    │   └── App.tsx
    └── package.json
```

### Core Backend Endpoints

1. `POST /api/routes/analyze/`

   * **Request Body:**

     ```json
     {
       "origin": "Chicago, IL",
       "destination": "Denver, CO",
       "departure_time": "2026-12-11T08:00:00Z",
       "load_weight_lbs": 45000,
       "sample_interval_miles": 25
     }
     ```
   * **Response:** Returns the 3 routes (sorted by recommendation rank), GeoJSON geometries, checkpoint arrays (with ETA, weather metrics, risk level), summary stats (`severe_miles`, `high_miles`, `avg_risk`, `duration_seconds`, `distance_miles`), and a `recommended: true/false` flag.

2. `POST /api/weather/corridor-heatmap/`

   * **Request Body:** Bounding box or corridor coordinates + `departure_time`.
   * **Response:** Pre-fetched 0–48 hour grid/corridor weather risk values so the frontend slider scrubs smoothly at 60fps without making new API calls on every slider tick.

---

## 6. Step-by-Step AI Implementation Plan

When prompting your AI assistant in VS Code, build in this order:

1. **Step 1 (Backend Risk Engine):** Implement `risk_engine.py` with unit tests covering all Wind/Rain/Snow thresholds, Load Weight overrides, and Route Ranking logic.
2. **Step 2 (Routing & Sampling):** Implement `directions.py` and `sampler.py` to fetch 3 routes and sample coordinates + ETAs every 10/25/50 miles.
3. **Step 3 (Weather Integration):** Implement `weather.py` using Open-Meteo's batch API to fetch hourly weather for all checkpoints and the 0–48h corridor heatmap grid.
4. **Step 4 (Frontend Setup & Map):** Set up React + Tailwind + MapLibre/Mapbox, render the 3 routes, interactive checkpoints, and route summary cards.
5. **Step 5 (Heatmap & Slider):** Add the WebGL heatmap layer and 0–48h forecast slider with smooth client-side state updates.
6. **Step 6 (Polish & Deploy):** Add loading states, error handling, README documentation, and deploy (e.g., Vercel for React, Render/Railway for Django).

---

## 7. Evaluation Criteria & Deliverables

* **40%** Routes, Weather, risk & recommendation logic
* **40%** UI, map & heatmap smoothness and performance
* **15%** Code quality
* **5%** Documentation & walkthrough

**Deliverables:**

* GitHub Repository (clean commits + `README.md`)
* Hosted Application (live URL)
* 5–10 minute Loom walkthrough explaining architecture, risk logic, and demoing the app.