# FuelRoute System Architecture

## 1. Architectural Style

FuelRoute is a **single-repository modular monolith** with strict separation between the React presentation client and the Django REST backend:

- **Decoupled Domain Apps:** `apps.routing`, `apps.stations`, and `apps.optimization` have zero cross-imports. `apps.api` acts as the thin composition layer (`backend/apps/api/services.py`) wiring routing, corridor matching, and fuel optimization together.
- **Server-Owned Business Logic:** All location validation, route normalization, geospatial matching, and fuel-cost optimization execute exclusively on the Django backend.
- **Zero Client Secrets:** OpenRouteService credentials (`ORS_API_KEY`) and database credentials reside solely in server environment variables.

---

## 2. System Topology

```text
                       HTTPS (Let's Encrypt TLS)
                                  │
                                  ▼
                ┌──────────────────────────────────┐
                │   Caddy Reverse Proxy (80/443)   │
                └──────┬────────────────────┬──────┘
                       │                    │
     fuelroute.*.sslip.io           api.fuelroute.*.sslip.io
                       │                    │
                       ▼                    ▼
        ┌──────────────────────┐   ┌───────────────────────────────┐
        │  Nginx SPA (8085)    │   │  Django + Gunicorn (8001)     │
        │  React + Leaflet UI  │──▶│  apps/api (composition)       │
        └──────────────────────┘   │  apps/routing (ORS + cache)   │
                                   │  apps/stations (corridor)     │
                                   │  apps/optimization (DP)       │
                                   └──────┬──────────────────┬─────┘
                                          │                  │
                           psycopg3 (5432)│                  │ HTTPS
                                          ▼                  ▼
                           ┌──────────────────┐   ┌──────────────────────┐
                           │  PostgreSQL 16   │   │  HeiGIT OpenRoute    │
                           │  FuelStation +   │   │  Service & Pelias    │
                           │  GeocodingCache  │   └──────────────────────┘
                           └──────────────────┘
```

---

## 3. Component Responsibilities

| Component | Path | Responsibility |
| --- | --- | --- |
| **API Composition** | `backend/apps/api/` | REST views (`/health/`, `/routes/calculate/`, `/routes/plan/`) and cross-app orchestration |
| **Stations & GIS** | `backend/apps/stations/` | OPIS CSV cleaning/import, offline Nominatim geocoding, PostgreSQL models, corridor matching |
| **Routing** | `backend/apps/routing/` | Provider abstraction (`OpenRouteServiceProvider`), U.S. bounds validation, geocode & route caches |
| **Optimization** | `backend/apps/optimization/` | Pure-Python minimum-cost partial-refueling solver (`optimize_fuel_stops`) |
| **Frontend SPA** | `frontend/src/` | React 19 + Tailwind CSS v4 + Leaflet/OpenStreetMap UI (`/`, `/planner`, `/status`) |

---

## 4. External API & Caching Strategy

- **Geocoding (`GET /pelias/v1/search`):** Uses `boundary.country=US` and `size=1`. Because Pelias resolves one address per request, a completely cold route makes **2** geocode calls + **1** directions call (`POST /openrouteservice/v2/directions/driving-car/geojson`) = **3 external calls**.
- **Independent Caching:**
  - Geocoding cache (`routing:geocode:v1:<sha256>`), default TTL `604800`s (7 days). Reverse or repeat-city routes reuse cached coordinates (**0** geocode calls).
  - Route cache (`routing:route:v1:<provider>:<profile>:...`), default TTL `3600`s (1 hour), yielding **0** external calls on repeated corridors.
- **Zero Per-Station Routing Calls:** Station proximity and mile markers are computed locally using PostgreSQL bounding-box filtering + geodesic projection.

---

## 5. Key Assumptions & Limitations

1. **Vehicle Parameters:** `500`-mile max range, `10` MPG (`50`-gallon tank), departing with a full tank and targeting `0` excess fuel at arrival.
2. **Straight-Line Proximity:** `distance_from_route_miles` measures geodesic distance from the route polyline rather than road detour distance via exits/ramps.
3. **Station Coordinate Coverage:** Only geocoded `FuelStation` rows (`geocoding_status='success'`) are eligible for route matching; public Nominatim rate limits (`>= 1.1s/req`) leave most of the `7,505` stations `pending` unless enriched via a batch/self-hosted geocoder.
4. **Default In-Memory Cache:** Django's default `LocMemCache` resets on container restart; configure Redis or `DatabaseCache` in `CACHES` for multi-worker persistence.
