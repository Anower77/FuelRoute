# FuelRoute System Architecture

## 1. System Topology

```mermaid
flowchart TB
    Client["Client Browser (HTTPS)"] --> Caddy["Caddy Reverse Proxy (:80 / :443, Let's Encrypt)"]

    Caddy -->|"fuelroute.*.sslip.io"| Nginx["Nginx Container (:8085)"]
    Caddy -->|"api.fuelroute.*.sslip.io"| Gunicorn["Django + Gunicorn + WhiteNoise (:8001)"]

    subgraph Frontend["React 19 SPA"]
        UI["TripPlannerPage + RouteMap (Leaflet / OSM)"]
    end

    subgraph Backend["Django Modular Monolith"]
        ApiApp["apps.api (REST Views & Orchestration)"]
        RoutingApp["apps.routing (Provider + Caches)"]
        StationsApp["apps.stations (Cleaning, Geocoder, GIS)"]
        OptApp["apps.optimization (Dijkstra Fuel Solver)"]
    end

    Nginx --> UI
    UI -->|"POST /api/v1/routes/plan/"| Caddy
    Gunicorn --> ApiApp
    ApiApp --> RoutingApp
    ApiApp --> StationsApp
    ApiApp --> OptApp

    RoutingApp -->|"HTTPS (Pelias + Directions)"| HeiGIT["HeiGIT OpenRouteService API"]
    StationsApp -->|"psycopg 3 (:5432)"| PG[("PostgreSQL 16")]
```

---

## 2. Modular Monolith Boundaries

Domain apps do not import one another. `apps.api` is the single orchestration layer.

```mermaid
flowchart LR
    API["apps.api"] --> Routing["apps.routing"]
    API --> Stations["apps.stations"]
    API --> Opt["apps.optimization"]

    Routing -.->|"0 cross-imports"| Stations
    Stations -.->|"0 cross-imports"| Opt
    Opt -.->|"Pure Python (0 Django View deps)"| Opt
```

| Layer | Path | Owns |
| --- | --- | --- |
| **Composition API** | `backend/apps/api/` | `/health/`, `/routes/calculate/`, `/routes/plan/`, cross-app orchestration |
| **Routing** | `backend/apps/routing/` | `OpenRouteServiceProvider`, U.S. bounds guard, geocode & route caches |
| **Stations & GIS** | `backend/apps/stations/` | OPIS CSV cleaning, batch import, offline Nominatim geocoder, corridor matcher |
| **Optimization** | `backend/apps/optimization/` | Discrete-state Dijkstra solver (`optimize_fuel_stops`) |
| **Presentation SPA** | `frontend/src/` | Interactive route inputs, Leaflet map markers, cost breakdown |

---

## 3. External API & Caching Flow

```mermaid
flowchart TD
    Req["Route Request (start, finish)"] --> GeoCheck{"Both addresses in Geocode Cache? (TTL 7d)"}
    GeoCheck -->|"Miss (cold)"| Pelias["GET /pelias/v1/search (boundary.country=US)"]
    Pelias --> GeoStore["Store under routing:geocode:v1:{sha256}"]
    GeoCheck -->|"Hit (warm)"| RouteCheck{"Route in Route Cache? (TTL 1h)"}
    GeoStore --> RouteCheck

    RouteCheck -->|"Miss"| ORS["POST /openrouteservice/v2/directions/driving-car/geojson"]
    ORS --> RouteStore["Store in routing:route:v1:..."]
    RouteCheck -->|"Hit"| LocalGIS["Local Corridor Match + Dijkstra (0 external calls)"]
    RouteStore --> LocalGIS
```

- **Cold uncached route:** `2` geocode calls + `1` directions call = **`3` external requests**.
- **Warm cities / new pair:** `0` geocode calls + `1` directions call = **`1` external request**.
- **Cached route:** **`0` external requests**.
- **Per-station routing:** **`0` calls** (all proximity calculations execute locally against PostgreSQL).

---

## 4. Key Design Constraints & Assumptions

1. **Vehicle Baseline:** `500`-mile range, `10` MPG (`50`-gal tank), starting full and targeting `0` excess fuel at destination.
2. **Corridor Proximity:** `distance_from_route_miles` is geodesic straight-line distance from the polyline, not road-exit detour distance.
3. **Offline Station Enrichment:** Only `FuelStation` rows with `geocoding_status='success'` match routes; public Nominatim rate limits (`>= 1.1s/req`) require batched offline runs or a self-hosted geocoder for all `7,505` rows.
4. **Cache Backend:** Default `LocMemCache` resets on container restart; swap `CACHES` to Redis/DatabaseCache for shared multi-worker caching.
