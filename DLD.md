# FuelRoute Detailed Low-Level Design (DLD)

## 1. End-to-End Request Sequence (`POST /api/v1/routes/plan/`)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client / React SPA
    participant V as RoutePlanView
    participant S as plan_optimal_fuel_route
    participant R as RouteCalculationService
    participant ORS as HeiGIT Pelias & ORS
    participant G as corridor_matching
    participant DB as PostgreSQL 16
    participant O as optimize_fuel_stops

    C->>V: POST /api/v1/routes/plan/ (start, finish, corridor_miles)
    V->>V: Validate via RoutePlanRequestSerializer
    V->>S: Call orchestration service
    S->>R: calculate(start, finish)
    alt Geocode Cache Miss
        R->>ORS: GET /pelias/v1/search (boundary.country=US)
        ORS-->>R: [lon, lat] + US country metadata
    end
    alt Route Cache Miss
        R->>ORS: POST /v2/directions/driving-car/geojson
        ORS-->>R: LineString geometry, distance_meters, duration_seconds, bbox
    end
    R-->>S: RouteCalculationResult
    S->>G: find_stations_along_route(geometry, corridor_miles)
    G->>DB: SELECT ... WHERE latitude BETWEEN ... AND longitude BETWEEN ...
    DB-->>G: Candidate FuelStation rows
    G-->>S: MatchedFuelStation[] ordered by mile_marker
    S->>O: optimize_fuel_stops(distance_miles, candidates, range, mpg)
    alt Distance <= Max Range
        O-->>S: 0 stops, cost = 0.00 USD
    else Multi-stop Feasible
        O-->>S: Optimal partial-refuel FuelStop[]
    else Corridor Gap > Max Range
        O-->>V: InfeasibleRouteError (HTTP 422)
    end
    S-->>V: FullRoutePlanResult
    V-->>C: 200 OK JSON (route, vehicle, fuel_summary, fuel_stops, assumptions)
```

---

## 2. Corridor Geospatial Projection (`apps.stations`)

```mermaid
flowchart TD
    Geo["GeoJSON LineString Coordinates"] --> BBox["Compute padded route bbox (corridor_miles)"]
    BBox --> SQL["1 PostgreSQL Query via idx_station_coords"]
    SQL --> Segs["Build _RouteSegment array (cumulative start_mile)"]
    Segs --> Tang["Project station onto local tangent plane (scaled by cos ref_lat)"]
    Tang --> Clamp["Clamp t in [0, 1] along each segment"]
    Clamp --> Hav["Exact haversine_miles(station, projected_point)"]
    Hav --> Filter{"min_dist within corridor_miles?"}
    Filter -->|"Yes"| Keep["Record mile_marker = seg.start_mile + t * seg.length"]
    Filter -->|"No"| Drop["Exclude station"]
    Keep --> Sort["Sort by (mile_marker, dist_from_route, retail_price, id)"]
```

- **Key file:** `backend/apps/stations/services/corridor_matching.py` (`EARTH_RADIUS_METERS = 6371008.8`).

---

## 3. Fuel Optimization Solver (`apps.optimization`)

```mermaid
flowchart TD
    Start["Input: total_distance_miles, candidates, max_range=500, mpg=10"] --> Short{"total_distance within max_range?"}
    Short -->|"Yes"| Zero["Return 0 stops, cost = $0.00"]
    Short -->|"No"| Dedup["Filter interior stations (0 to total); keep cheapest at identical coords"]
    Dedup --> Gap{"Any consecutive gap exceeds max_range?"}
    Gap -->|"Yes"| Fail["Raise InfeasibleRouteError (HTTP 422)"]
    Gap -->|"No"| Dijkstra["Dijkstra on state (station_idx, quantized_fuel_miles)"]

    subgraph Transitions["Heap Transitions from Station i"]
        T1["To Destination (rem within max_range): buy exact deficit"]
        T2["To Station j (fuel covers leg): pass through without buying"]
        T3["To Station j (fuel under leg): buy exact deficit (partial)"]
        T4["To Station j: fill full tank (max_range - fuel) at station i"]
    end

    Dijkstra --> Transitions
    Transitions --> Recon["Reconstruct stops where bought_gallons exceeds 1e-5"]
```

- **Key file:** `backend/apps/optimization/services.py`.

---

## 4. Module & Error Mapping

### Routing Guardrails (`apps.routing`)
- `RouteCalculationService` rejects identical normalized strings and explicit non-U.S. suffixes (`_NON_US_SUFFIX_RE`).
- `OpenRouteServiceProvider` enforces `boundary.country=US`, country metadata (`US`/`USA`/`United States`), and U.S. coordinate bounding boxes (Contiguous U.S., Alaska, Hawaii, PR/USVI).

### Exception-to-HTTP Status Table

| Exception | HTTP | `error.code` |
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

## 5. Frontend Module Flow (`frontend/src/`)

```mermaid
flowchart LR
    Page["TripPlannerPage.jsx"] -->|"planRoute()"| Service["services/routeService.js"]
    Service -->|"apiPost('/routes/plan/')"| Client["services/apiClient.js"]
    Client -->|"HTTP JSON"| Backend["Django REST API"]
    Page --> Cards["4 Summary Cards & Fuel Stops Table"]
    Page --> Map["components/RouteMap.jsx (Leaflet + OSM)"]
    Map --> Layers["FitRouteBounds + Polyline + A/B Pins + Numbered Markers"]
```
