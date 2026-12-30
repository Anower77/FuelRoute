# FuelRoute Detailed Low-Level Design (DLD)

## 1. End-to-End Request Flow (`POST /api/v1/routes/plan/`)

```text
Client ──POST /api/v1/routes/plan/──▶ RoutePlanView (apps/api/views.py)
                                        │
                                        ▼ RoutePlanRequestSerializer
                                        │
                                        ▼ plan_optimal_fuel_route() (apps/api/services.py)
                                        ├──▶ RouteCalculationService.calculate() (apps/routing/services.py)
                                        │      ├─ Cache hit/miss on start & finish addresses
                                        │      ├─ OpenRouteServiceProvider.geocode_address()
                                        │      └─ OpenRouteServiceProvider.calculate_route()
                                        ├──▶ find_stations_along_route() (apps/stations/services/corridor_matching.py)
                                        │      └─ 1 indexed PostgreSQL bbox query + metric projection
                                        └──▶ optimize_fuel_stops() (apps/optimization/services.py)
                                               └─ Discrete-state Dijkstra shortest path
```

---

## 2. Module Specifications

### 2.1 `apps.routing`
- **`providers/base.py`**: Defines `BaseRoutingProvider`, `GeocodedLocation(address, coordinates, label, country_code)`, and `NormalizedRoute` (`meters_to_miles = meters / 1609.344`, `seconds_to_minutes = seconds / 60.0`).
- **`providers/openrouteservice.py`**:
  - `geocode_address(address)`: Calls `ORS_GEOCODE_URL` with `boundary.country=US`, validates country metadata (`US`/`USA`/`United States`) and `_is_within_us_bounds(lon, lat)` (contiguous U.S., Alaska, Hawaii, PR/USVI).
  - `calculate_route(start, finish)`: `POST {ORS_BASE_URL}/v2/directions/{profile}/geojson` with `Authorization: <ORS_API_KEY>`, preserving full GeoJSON `LineString` coordinates and `bbox`.
- **`services.py`**: `RouteCalculationService` rejects blank/identical inputs, rejects explicit non-U.S. country suffixes (`_NON_US_SUFFIX_RE`), tracks `ExternalCallMetrics`, and caches geocode/route results independently.

### 2.2 `apps.stations`
- **`services/data_cleaning.py`**:
  - `clean_station_csv(csv_path)` normalizes whitespace and state codes, rejects missing fields, invalid identifiers, non-U.S. provinces (`non_us_location`), invalid prices (`0 < price <= 25.00000000`), and exact duplicates (`exact_duplicate`), returning `(accepted_records, CleaningReport)` with explicit `RejectedRecord` reasons.
  - Preserves distinct records sharing an `OPIS Truckstop ID`.
- **`services/importer.py`**: `import_fuel_stations_from_csv(csv_path, batch_size=1000)` loads existing keys in 1 `values_list(...)` query, pre-fills coordinates from `GeocodingCache`, and inserts via `bulk_create(..., ignore_conflicts=True)`.
- **`services/geocoding.py`**: `NominatimGeocodingProvider` + `GeocodingService` enforces `>= 1.0s` rate limiting, caches results by SHA-256 `address_key`, tries full address before falling back to structured `city + state`, and supports `--retry-failed`.
- **`services/corridor_matching.py`**:
  - Queries candidates inside `[min_lat - lat_pad, max_lat + lat_pad] × [min_lon - lon_pad, max_lon + lon_pad]`.
  - Precomputes `_RouteSegment`s with per-segment padded bounds and local metric tangent-plane vectors (`EARTH_RADIUS_METERS = 6371008.8`, scaled by `cos(ref_lat)`).
  - Clamps projection $t \in [0, 1]$, computes exact `haversine_miles` to the projected point, records cumulative `mile_marker`, filters `<= corridor_miles`, and sorts by `(mile_marker, distance_from_route_miles, retail_price, id)`.

### 2.3 `apps.optimization`
- **`services.py`**: `optimize_fuel_stops(total_distance_miles, stations, max_range_miles=500.0, fuel_efficiency_mpg=10.0)`
  1. If `total_distance_miles <= max_range_miles`, returns `0` stops (`total_fuel_cost_usd = 0.0`, `total_fuel_consumed_gallons = total_distance_miles / mpg`).
  2. `_deduplicate_colocated_stations` filters `0 < mile_marker < total_distance_miles` and keeps the lowest valid price at identical `(lon, lat, mile_marker)`.
  3. Validates structural gap feasibility; raises `InfeasibleRouteError` (`HTTP 422`) on any gap `> max_range_miles`.
  4. Runs Dijkstra (`heapq`) over state `(station_idx, quantized_remaining_fuel_miles)` from Start (`mile=0, fuel=max_range_miles`) to Destination:
     - Direct finish if `total_distance_miles - m_i <= max_range_miles` (buys exact deficit).
     - Exact jump to downstream `j` arriving with `0` fuel (or passing through if `fuel > leg`).
     - Full tank refill to `max_range_miles` before advancing to `j`.
  5. Reconstructs only stops where `bought_gallons > 1e-5`, rounding `gallons_purchased` (`3` decimals) and `cost_usd` (`2` decimals).

---

## 3. Exception-to-HTTP Mapping

| Exception | HTTP Status | Error Code |
| --- | --- | --- |
| `RoutePlanRequestSerializer` / `RoutingValidationError` | `400` | `validation_error` / `invalid_route_request` |
| `LocationNotFoundError` / `LocationOutsideUSError` | `400` | `location_not_found` / `location_outside_us` |
| `InvalidOptimizationInputError` | `400` | `invalid_optimization_input` |
| `InfeasibleRouteError` | `422` | `infeasible_fuel_route` |
| `ProviderRateLimitError` | `429` | `rate_limit_exceeded` |
| `ProviderCommunicationError` / `MalformedProviderResponseError` | `502` | `provider_error` / `malformed_provider_response` |
| `ProviderConfigurationError` | `503` | `routing_provider_not_configured` |
| `ProviderTimeoutError` | `504` | `provider_timeout` |

---

## 4. Frontend Module Design (`frontend/src/`)

- **`services/apiClient.js`**: Centralized `apiGet` / `apiPost` reading `VITE_API_BASE_URL` and extracting `error.message` + `details`.
- **`services/routeService.js`**: `planRoute({ start, finish, corridorMiles })` → `POST /routes/plan/`.
- **`pages/TripPlannerPage.jsx`**: Form state (`start`, `finish`, `corridorMiles`), 4 summary cards (Route Summary, Fuel Consumption, Recommended Stops, Total Estimated Fuel Cost), ordered stops table, and explicit assumptions banner.
- **`components/RouteMap.jsx`**: Leaflet `MapContainer` + OpenStreetMap tiles, `FitRouteBounds`, emerald `Polyline`, Start (`A`) / Finish (`B`) pins, and numbered `L.divIcon` markers with interactive `Popup`s.
