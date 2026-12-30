# FuelRoute Architecture (Phases 1–5)

## Overview

FuelRoute is a U.S. fuel-cost optimization and road-trip planning application organized as a **single-repository modular monolith** with decoupled backend and frontend layers.

- **Single Repository & History:** Both `backend/` and `frontend/` live inside one Git repository (`FuelRoute/`), ensuring atomic cross-stack changes, unified documentation, and streamlined local development.
- **Logical Independence:** The backend and frontend communicate strictly over HTTP/JSON REST APIs. Neither layer imports code or shares build artifacts with the other.
- **Server-Owned Business Logic:** All data ingestion, cleaning, geocoding, and future routing/optimization algorithms reside exclusively in the Django backend (`backend/apps/`). The React frontend remains unchanged in Phase 2.

---

## System Topology

```text
┌─────────────────────────────┐        HTTP / JSON (CORS)        ┌──────────────────────────────┐
│   React + Vite Frontend     │ ───────────────────────────────▶ │  Django + DRF Backend        │
│   (localhost:5173)          │                                  │  (localhost:8000)            │
│                             │ ◀─────────────────────────────── │                              │
│  • Tailwind CSS UI          │      /api/v1/health/, /routes/   │  • config/ (settings, urls)  │
│  • Leaflet + OpenStreetMap  │                                  │  • apps/api/ (composes route   │
└─────────────────────────────┘                                  │      + station corridor match) │
                                                                 │  • apps/stations/ (Phase 2+4)│
                                                                 │  • apps/routing/ (Phase 3)   │
                                                                 │  • apps/optimization/ (Ph 5) │
                                                                 └──────┬───────────────┬───────┘
                                                                        │               │
                                                        psycopg (5432)  │               │ HTTPS (ORS / Offline Nominatim)
                                                                        ▼               ▼
                                                         ┌──────────────────┐   ┌───────────────────────┐
                                                         │  PostgreSQL 16   │   │  OpenRouteService     │
                                                         │ (FuelStation +   │   │  Geocoding &          │
                                                         │  GeocodingCache) │   │  Directions API       │
                                                         └──────────────────┘   └───────────────────────┘
```

---

## Backend Architecture (`backend/`)

- **Framework:** Django 6.1 + Django REST Framework 3.18
- **Database Driver:** `psycopg` v3 connecting to PostgreSQL 16
- **CORS:** `django-cors-headers` configured via `CORS_ALLOWED_ORIGINS`
- **Configuration:** `python-dotenv` loads `backend/.env` for local development.

---

## Phase 2: Fuel Station Data Management (`apps.stations`)

### 1. Source CSV Schema (`data/fuel-prices-for-be-assessment.csv`)

| CSV Column | Meaning | Observed Characteristics |
| --- | --- | --- |
| `OPIS Truckstop ID` | OPIS station identifier | Positive integer (up to 5 digits); repeats across multiple price quotes and minor name variations |
| `Truckstop Name` | Station display/brand name | Up to 45 chars; occasional plural/DBA variations for same OPIS ID |
| `Address` | Highway exit / corridor descriptor | Up to 53 chars; predominantly highway exits (e.g. `I-44, EXIT 283 & US-69`) rather than numbered street addresses |
| `City` | Municipality name | Up to 25 chars trimmed; raw CSV contains heavy trailing space padding |
| `State` | 2-letter state or province code | 48 contiguous U.S. states (`7,531` rows) + 9 Canadian provinces (`620` rows) |
| `Rack ID` | Wholesale pricing rack ID | Positive integer (up to 3 digits) |
| `Retail Price` | Fuel retail price (USD/gal) | Decimal with up to 8 fractional digits (e.g. `3.00733333`) |

See [data-quality-report.md](data-quality-report.md) for the complete dataset inspection.

### 2. Data-Cleaning Decisions (`apps/stations/services/data_cleaning.py`)

1. **Non-destructive parsing:** The original CSV is never modified.
2. **Whitespace & state normalization:** Outer/redundant internal spaces are stripped (`"New Castle                              "` -> `"New Castle"`); state codes are uppercased.
3. **Explicit rejection tracking:** No suspicious record is silently dropped. Every rejected row is logged with a `reason_code` and `reason_detail`:
   - `non_us_location` (`620` Canadian province rows excluded from the U.S. dataset)
   - `exact_duplicate` (`26` exact duplicate U.S. rows removed)
   - `missing_required_field`, `invalid_station_identifier`, `invalid_or_non_us_state`, `invalid_fuel_price` (validated against `0 < price <= 25.00000000`)
4. **Preserving repeated OPIS IDs:** Repeated `OPIS Truckstop ID` values with different `Retail Price` or `Truckstop Name` values are **not** collapsed or merged, preventing loss of distinct price entries or accidental merging of different stations.

### 3. Database Design (`apps/stations/models.py`)

#### PostGIS Compatibility Decision
The current environment runs `postgres:16-alpine` without the PostGIS extension and without OS-level GDAL/GEOS libraries. Therefore, `FuelStation` stores coordinates as indexed `DecimalField(max_digits=9, decimal_places=6)` columns (`latitude`, `longitude`) rather than introducing a broken or unsupported PostGIS dependency. This remains straightforward to migrate to `PointField` in a future phase if PostGIS-enabled PostgreSQL is adopted.

#### `FuelStation` (`stations_fuel_station`)
- **Core fields:** `opis_id` (`PositiveIntegerField`, indexed, **not unique**), `name` (`CharField(255)`), `address` (`CharField(255)`), `city` (`CharField(100)`, indexed), `state` (`CharField(2)`, indexed), `rack_id` (`PositiveIntegerField`, indexed), `retail_price` (`DecimalField(max_digits=12, decimal_places=8)`).
- **Geocoding fields:** nullable `latitude`/`longitude` (`DecimalField(9, 6)`), `geocoding_status` (`pending | success | failed | skipped`, indexed), `geocoding_precision` (`address | city | ''`), `geocoding_error`, `geocoded_at`.
- **Timestamps:** `created_at`, `updated_at`.
- **Indexes:** `(state, retail_price)`, `(city, state)`, `(latitude, longitude)`, `(opis_id, state)`, plus single-column indexes on `opis_id`, `city`, `state`, `rack_id`, `geocoding_status`.
- **Constraints:**
  - `UniqueConstraint` (`uniq_fuel_station_record`) on `(opis_id, name, address, city, state, rack_id, retail_price)` — justified by the source data so exact duplicates are prevented and imports are idempotent while preserving repeated OPIS IDs with distinct prices or names.
  - `CheckConstraint` (`chk_fuel_station_positive_price`) ensuring `retail_price > 0`.

#### `GeocodingCache` (`stations_geocoding_cache`)
- Keyed by `address_key` (SHA-256 of normalized `address|city|state|US`).
- Stores cached `latitude`, `longitude`, `provider`, `status`, `precision`, `query_used`, `attempt_count`, `last_error`, `last_attempted_at`.

### 4. Batch CSV Import (`manage.py import_fuel_stations`)

- Streams CSV rows via `clean_station_csv(...)`.
- Fetches existing record signatures in **1** bulk `values_list(...)` query and pre-checks `GeocodingCache` in **1** query.
- Inserts only new records via `FuelStation.objects.bulk_create(..., batch_size=1000, ignore_conflicts=True)`.
- Re-running the command creates `0` duplicates and preserves existing coordinates and geocoding statuses.

### 5. Geocoding Strategy (`apps/stations/services/geocoding.py` & `manage.py geocode_fuel_stations`)

- **Configurable provider:** Controlled via `GEOCODING_PROVIDER`, `GEOCODING_BASE_URL`, `GEOCODING_USER_AGENT`, `GEOCODING_RATE_LIMIT_SECONDS` (minimum 1.0s), `GEOCODING_TIMEOUT_SECONDS`, and `GEOCODING_API_KEY`.
- **Two-step Nominatim resolution:** Queries full address (`{address}, {city}, {state}, USA`) first (`precision='address'`); if no match is returned (expected for highway-exit descriptors), falls back to structured `city + state + United States` (`precision='city'`). Never fabricates coordinates on failure.
- **Address-level caching & deduplication:** Stations sharing an identical normalized address share one `GeocodingCache` lookup/request, updating all matching `FuelStation` rows together.
- **Offline only:** Geocoding is executed strictly via management commands (`--limit`, `--retry-failed`, `--state`), never during API/route requests.

### 6. Known Limitations (Phase 2)

1. **Highway-exit address precision:** Most OPIS truckstop addresses use exit descriptors (e.g., `I-44, EXIT 283 & US-69`) rather than numbered street addresses, so free OpenStreetMap Nominatim often resolves via the structured `city + state` fallback (`precision='city'`).
2. **Public Nominatim rate limit:** At `>= 1.1s` per request (and up to 2 requests when falling back from address to city), enriching all ~`6,626` unique U.S. addresses against public Nominatim would take several hours; only a small permitted sample is enriched in Phase 2. Full bulk enrichment should use a self-hosted Nominatim/Pelias instance or a permitted commercial/batch geocoding service configured via `GEOCODING_PROVIDER` / `GEOCODING_BASE_URL`.
3. **No fuel matching or optimization yet:** Route calculation returns full geometry only; corridor matching is composed at `apps/api` and fuel-stop optimization is deferred to Phase 5.

---

## Phase 4: Geospatial Corridor Matching & Live Map (`apps.stations` + `apps.api` + `frontend/`)

### 1. Route-to-Station Matching (`apps/stations/services/corridor_matching.py`)

`find_stations_along_route(geometry, corridor_miles=None)` matches geocoded `FuelStation` records to a route GeoJSON `LineString` using local geospatial calculations only (zero external routing API calls per station):

1. **Database bounding-box pre-filter:** Computes the route's `[min_lon, min_lat, max_lon, max_lat]` padded conservatively by `corridor_miles` (`lat_pad = corridor_miles / 68.7`, `lon_pad = corridor_miles / (69.172 * cos(max_abs_lat))`) and queries only `FuelStation` rows with non-null coordinates inside that box via the `(latitude, longitude)` index (`idx_station_coords`).
2. **Per-segment bounding-box pruning:** Prunes route segments whose padded bounding box does not contain the candidate station.
3. **Metric tangent-plane projection + Haversine distance:** Converts segment endpoints and candidate coordinates into local metric East/North offsets (`meters` using `cos(ref_lat)`), projects the station onto each candidate segment ($t \in [0, 1]$), computes exact Haversine distance in statute miles (`1 mile = 1609.344 m`) from the station to the closest point on the segment, and derives the cumulative geodesic **mile marker** along the route.
4. **Ordering:** Filters `distance_from_route_miles <= corridor_miles` and sorts stations by `(mile_marker, distance_from_route_miles, retail_price, id)`.

### 2. Corridor Configuration & Composition API

- **Defaults:** Configured via `DEFAULT_CORRIDOR_MILES` (default `5.0`) and `MAX_CORRIDOR_MILES` (default `50.0`) in `backend/config/settings.py` / `backend/.env`. Requests may also pass `"corridor_miles"` in the `POST /api/v1/routes/calculate/` body.
- **Composition (`apps/api/services.py` & `apps/api/views.py`):** `calculate_route_with_stations(...)` calls `RouteCalculationService.calculate(...)` **once** (preserving independent geocode and route caching) and passes the resulting GeoJSON geometry to `find_stations_along_route(...)`, returning `route`, `corridor_miles`, `station_count`, and `stations`. This keeps `apps.routing` and `apps.stations` decoupled.

### 3. Live Map Visualization (`frontend/`)

- `frontend/src/pages/TripPlannerPage.jsx` (`/planner`) provides start/destination/corridor inputs, loading/empty/error states, summary cards (total distance, drive time, matching station count), and an ordered station table.
- `frontend/src/components/RouteMap.jsx` renders OpenStreetMap tiles via Leaflet, fits bounds to the returned route `LineString`, draws the route polyline, and renders clickable fuel station markers displaying name, address, fuel price, distance off route, and mile marker.

### 4. Known Limitations (Phase 4)

1. **Straight-line proximity vs. driving detour:** `distance_from_route_miles` measures straight-line geodesic distance from a station to the nearest point on the route polyline—**not** actual driving detour distance via highway ramps and local roads.
2. **Coordinate coverage:** Only `FuelStation` records with populated coordinates (`geocoding_status='success'`) can be matched; un-geocoded (`pending` / `failed`) stations are skipped until enriched.
3. **Multiple price rows per OPIS ID:** Because Phase 2 preserves distinct price entries for repeated `OPIS Truckstop ID`s, a single physical station with multiple price quotes appears once per database row until Phase 5 fuel-stop optimization.
4. **Fuel-stop optimization:** Implemented in Phase 5 (`apps.optimization` + `POST /api/v1/routes/plan/`).

---

## Phase 5: Fuel-Stop Optimization & End-to-End Integration (`apps.optimization` + `apps.api` + `frontend/`)

### 1. Optimization Engine (`apps/optimization/services.py`)

`optimize_fuel_stops(...)` is a pure-Python Dijkstra shortest-path solver over discrete optimal tank states `(station_index, remaining_fuel_miles)` (decoupled from Django views and ORM):

- **Vehicle parameters:** `VEHICLE_MAX_RANGE_MILES = 500.0`, `VEHICLE_FUEL_EFFICIENCY_MPG = 10.0` (`50.0`-gallon tank capacity).
- **Short trips (`<= 500` mi):** Returns `0` refueling stops (`total_fuel_cost_usd = 0.0`, `total_fuel_consumed_gallons = distance / 10.0`).
- **Multi-stop trips (`> 500` mi):** Evaluates reachable stops within `max_range_miles`, choosing exact partial refueling (to reach a cheaper downstream station or destination with `0` remaining fuel) vs. filling to full tank before costlier stretches.
- **Infeasible routes:** Any gap `> 500` miles (or empty corridor) raises `InfeasibleRouteError` (`HTTP 422`), never recommending unreachable stations or fabricating data.
- **Co-located duplicates:** Stations sharing identical coordinates collapse to the lowest valid retail price at that site.

### 2. Primary Endpoint: `POST /api/v1/routes/plan/`

Composes `RouteCalculationService` -> `find_stations_along_route` -> `optimize_fuel_stops` in `apps/api/services.py` (`1` DB query, `0` per-station routing API calls, reusing independent geocode & route caches).

---

## Phase 3: OpenRouteService Routing Integration (`apps.routing`)

### 1. Module Structure

```text
backend/apps/routing/
├── providers/
│   ├── base.py              # BaseRoutingProvider, GeocodedLocation, NormalizedRoute
│   └── openrouteservice.py  # OpenRouteServiceProvider (HTTP, timeouts, US bounds, normalization)
├── exceptions.py            # Typed domain & provider errors mapped to HTTP status codes
├── services.py              # RouteCalculationService, independent geocode/route caching, call metrics
├── serializers.py           # Request validation (start, finish, non-identical check)
├── views.py                 # POST /api/v1/routes/calculate/
└── urls.py
```

### 2. Environment Variables (`backend/.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `ORS_API_KEY` | `""` | Server-only OpenRouteService API key (never exposed to frontend) |
| `ORS_BASE_URL` | `https://api.heigit.org/openrouteservice` | HeiGIT OpenRouteService base URL |
| `ORS_GEOCODE_URL` | `https://api.heigit.org/pelias/v1/search` | HeiGIT Pelias geocoding endpoint URL |
| `ORS_PROFILE` | `driving-car` | Directions routing profile |
| `ORS_TIMEOUT_SECONDS` | `15.0` | HTTP request timeout in seconds |
| `ROUTING_GEOCODE_CACHE_TTL` | `604800` | Geocode cache TTL in seconds (7 days) |
| `ROUTING_ROUTE_CACHE_TTL` | `3600` | Route response cache TTL in seconds (1 hour) |

### 3. External API Integration & Call Strategy

- **Geocoding (`GET /pelias/v1/search`):** Uses `boundary.country=US` and `size=1`. Because HeiGIT Pelias `/pelias/v1/search` does not support batching multiple addresses in one request, resolving two uncached addresses takes **2** geocoding requests (`start` and `finish`), followed by **1** `POST /openrouteservice/v2/directions/driving-car/geojson` request (**3 external calls total on a completely cold route**).
- **Independent Caching:**
  - Geocoding results are cached independently under `routing:geocode:v1:<sha256>` (7-day default TTL). Repeat or reverse trips (e.g., `Chicago -> New York` after `New York -> Chicago`) reuse cached coordinates (**0** geocoding calls, **1** directions call).
  - Route results are cached under `routing:route:v1:<provider>:<profile>:<lon1>,<lat1>:<lon2>,<lat2>` (1-hour default TTL), yielding **0** external calls on repeat requests for the same corridor.
- **US-Only Validation:** Enforces `boundary.country=US` on the request, validates returned `country_a` / `country_code` / `country` properties, and verifies coordinates fall within U.S. geographic bounds.
- **Geometry Preservation:** `POST /v2/directions/driving-car/geojson` returns the complete GeoJSON `LineString` coordinate array and `bbox` without simplification, ready for Phase 4 fuel station corridor matching.

### 4. API Endpoint: `POST /api/v1/routes/calculate/`

- **Request:** `{"start": "New York, NY, USA", "finish": "Chicago, IL, USA"}`
- **Success (`200 OK`):** Returns `success: true` and `route` with `start`, `finish`, `distance_meters`, `distance_miles` (`meters / 1609.344`), `duration_seconds`, `duration_minutes`, full GeoJSON `geometry`, and `bbox`.
- **Error Mapping:**
  - `400 Bad Request`: missing/empty/identical inputs, `location_not_found`, `location_outside_us`
  - `429 Too Many Requests`: `rate_limit_exceeded` from ORS
  - `502 Bad Gateway`: upstream HTTP/network errors or malformed responses
  - `503 Service Unavailable`: `ORS_API_KEY` not configured
  - `504 Gateway Timeout`: upstream request timeout

### 5. Known Limitations (Phase 3)

1. **In-memory default cache:** Django's default `LocMemCache` is per-process and resets on server restart; production deployments should configure Redis or `DatabaseCache` in `CACHES`.
2. **No multi-address ORS geocoding batch:** ORS Pelias `/geocode/search` requires one request per uncached address (`2` geocode calls on a cold trip).
3. **No fuel station matching yet:** Route calculation returns full geometry only; station proximity and fuel optimization are deferred to Phase 4+.
