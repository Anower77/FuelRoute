# FuelRoute High-Level Design (HLD)

## 1. High-Level Architecture Diagram

```mermaid
flowchart TD
    classDef client fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef edge fill:#e0f2fe,stroke:#0284c7,color:#0f172a
    classDef app fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef db fill:#eff6ff,stroke:#2563eb,color:#0f172a
    classDef ext fill:#fffbeb,stroke:#d97706,color:#0f172a

    Client["Postman / Web Browser"]:::client -->|"HTTPS 443"| Edge["Caddy TLS Gateway"]:::edge

    Edge -->|"Web UI"| SPA["React + Leaflet SPA"]:::edge
    Edge -->|"REST JSON"| Gateway["Django + DRF API (Gunicorn)"]:::app
    SPA -->|"POST /api/v1/routes/plan/"| Edge

    subgraph Core["Modular Backend Services"]
        direction TB
        Orch["apps.api (Orchestrator)"]:::app
        Route["apps.routing (Provider + Cache)"]:::app
        Station["apps.stations (GIS Corridor Match)"]:::app
        Opt["apps.optimization (Dijkstra Solver)"]:::app

        Orch --> Route
        Orch --> Station
        Orch --> Opt
    end

    Gateway --> Orch
    Route -->|"Max 3 Cold Calls"| ORS["HeiGIT Pelias & ORS API"]:::ext
    Route <-->|"Shared Cache"| PG[("PostgreSQL 16 (Stations + Cache)")]:::db
    Station -->|"1 SQL BBox Query"| PG
```

---

## 2. End-to-End Execution Pipeline

```mermaid
flowchart TD
    classDef step fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef dec fill:#f8fafc,stroke:#64748b,color:#0f172a
    classDef err fill:#fef2f2,stroke:#dc2626,color:#0f172a

    In["1. Validate US Start & Finish"]:::step --> Geo{"2. Geocode & Route Cached?"}:::dec
    Geo -->|"Miss"| Fetch["Fetch Pelias + ORS (Max 3 Calls)"]:::step
    Geo -->|"Hit"| Match["3. Query Stations in Route BBox (1 SQL)"]:::step
    Fetch --> Match

    Match --> Dist["4. Compute Geodesic Dist & Mile Marker"]:::step
    Dist --> Range{"5. Route Within 500 mi?"}:::dec
    Range -->|"Yes"| Zero["Return 0 Stops ($0.00 En-Route Fuel)"]:::step
    Range -->|"No"| Solve["6. Dijkstra Partial-Refuel Optimization"]:::step

    Solve -->|"Unreachable Gap"| E422["HTTP 422 Infeasible Route"]:::err
    Solve -->|"Feasible"| Out["HTTP 200 Route, Stops & Total Cost"]:::step
```

---

## 3. Core Design Decisions & Rationale

| Area | High-Level Choice | Why It Matters |
| --- | --- | --- |
| **Application Style** | Decoupled Modular Monolith (`apps.routing`, `apps.stations`, `apps.optimization`, `apps.api`) | Clean separation of concerns without microservice latency or deployment overhead |
| **Routing & Geocoding** | HeiGIT OpenRouteService + Pelias (`boundary.country=US`) | Free driving geometry + U.S.-restricted geocoding, strictly 1 directions call per uncached route |
| **Shared Caching** | PostgreSQL `DatabaseCache` (`fuelroute_api_cache`) | Shared across all 3 Gunicorn workers and container restarts (`0` external calls on repeat trips) |
| **Station Data Pipeline** | Offline CSV cleaning + GeoNames/Nominatim enrichment (`7,505 / 7,505` stations) | Zero external geocoding during live API requests; cleans 620 Canadian & 26 duplicate rows |
| **Corridor Filtering** | 1 PostgreSQL BBox query + 2D grid index + tangent-plane & Haversine projection | Sub-50ms spatial filtering across dense cross-country routes with zero per-station routing calls |
| **Fuel Optimization** | Shortest-path Dijkstra over `(station_idx, remaining_fuel)` | Guarantees global minimum cost with partial refueling and reachability feasibility (`500` mi / `10` MPG) |

---

## 4. Non-Functional Guarantees

- **Latency & Call Budget:** `<= 3` external calls cold (`2` geocodes + `1` directions), `0` calls cached (`~1.1s–1.6s` live response).
- **Security:** API keys and DB credentials stay strictly server-side in environment variables; U.S.-only guard rejects foreign inputs.
- **Verification & Delivery:** `49` automated Django tests (mocked HTTP) + Vite production build + GitHub Actions CI/CD to Docker + Caddy HTTPS.
