# FuelRoute High-Level Design (HLD)

## 1. High-Level Architecture Diagram

![FuelRoute Modular Monolith Backend Services](images/hld-architecture.png)

---

## 2. End-to-End Execution Pipeline

![FuelRoute End-to-End Execution Pipeline](images/hld-pipeline.png)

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
