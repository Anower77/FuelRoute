# FuelRoute System Architecture

## 1. System Topology

```mermaid
flowchart TD
    classDef client fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef edge fill:#e0f2fe,stroke:#0284c7,color:#0f172a
    classDef app fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef db fill:#eff6ff,stroke:#2563eb,color:#0f172a
    classDef ext fill:#fffbeb,stroke:#d97706,color:#0f172a

    Client["User Browser"]:::client -->|"HTTPS 443"| Caddy["Caddy TLS Proxy"]:::edge

    Caddy -->|"Web UI"| Nginx["Nginx SPA (:8085)"]:::edge
    Caddy -->|"API & Admin"| Gunicorn["Django + Gunicorn (:8001)"]:::edge

    Nginx --> SPA["React + Leaflet UI"]:::app
    SPA -->|"REST JSON"| Caddy

    subgraph Backend["Django Modular Monolith"]
        direction TB
        API["apps.api (Orchestration)"]:::app
        Routing["apps.routing (ORS + Cache)"]:::app
        Stations["apps.stations (Corridor GIS)"]:::app
        Opt["apps.optimization (Dijkstra)"]:::app

        API --> Routing
        API --> Stations
        API --> Opt
    end

    Gunicorn --> API
    Routing -->|"HTTPS"| HeiGIT["HeiGIT Pelias & ORS"]:::ext
    Stations -->|"SQL BBox"| PG[("PostgreSQL 16 (:5432)")]:::db
```

---

## 2. Module Boundaries & Responsibilities

`apps.api` is the sole composition layer; domain apps (`routing`, `stations`, `optimization`) have zero cross-imports.

| Layer | Path | Owns |
| --- | --- | --- |
| **Composition API** | `backend/apps/api/` | `/health/`, `/routes/calculate/`, `/routes/plan/`, orchestration |
| **Routing** | `backend/apps/routing/` | `OpenRouteServiceProvider`, U.S. bounds guard, geocode & route caches |
| **Stations & GIS** | `backend/apps/stations/` | OPIS CSV cleaning, batch import, offline Nominatim geocoder, corridor matcher |
| **Optimization** | `backend/apps/optimization/` | Pure-Python discrete-state Dijkstra solver (`optimize_fuel_stops`) |
| **Frontend SPA** | `frontend/src/` | Route inputs, Leaflet map markers, fuel cost & stop breakdown |

---

## 3. External API & Cache Decision Flow

```mermaid
flowchart TD
    classDef step fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef decision fill:#f8fafc,stroke:#64748b,color:#0f172a
    classDef ext fill:#fffbeb,stroke:#d97706,color:#0f172a
    classDef db fill:#eff6ff,stroke:#2563eb,color:#0f172a

    Req["Route Request"]:::step --> GeoHit{"Geocode Cached? (7d)"}:::decision
    GeoHit -->|"Miss"| Pelias["Pelias US Geocode"]:::ext
    Pelias --> GeoSave[("Save Geocode Cache")]:::db
    GeoHit -->|"Hit"| RouteHit{"Route Cached? (1h)"}:::decision
    GeoSave --> RouteHit

    RouteHit -->|"Miss"| ORS["ORS Driving Directions"]:::ext
    ORS --> RouteSave[("Save Route Cache")]:::db
    RouteHit -->|"Hit"| Local["Local GIS + Dijkstra (0 API calls)"]:::step
    RouteSave --> Local
```

| Request State | Geocode Calls | Directions Calls | Total External Calls |
| --- | --- | --- | --- |
| **Cold uncached route** | `2` | `1` | **`3`** |
| **Cached cities, new corridor** | `0` | `1` | **`1`** |
| **Cached route** | `0` | `0` | **`0`** |
| **Per-station matching** | `0` | `0` | **`0`** (local PostgreSQL + geodesic math) |

---

## 4. Key Constraints & Assumptions

1. **Vehicle Baseline:** `500`-mile range, `10` MPG (`50`-gallon tank), full tank at start, `0` excess fuel target at finish.
2. **Corridor Proximity:** `distance_from_route_miles` is straight-line geodesic distance from the route polyline, not highway exit detour distance.
3. **Station Coordinate Coverage:** All `7,505` U.S. stations are enriched offline using `us_city_coordinates.csv` (GeoNames city centroids) alongside higher-precision Nominatim highway-exit entries, requiring zero external calls during live route requests.
4. **Shared PostgreSQL Cache:** Uses `DatabaseCache` (`fuelroute_api_cache`) so all Gunicorn workers share geocode and route caches across requests and container restarts.
