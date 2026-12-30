# FuelRoute — 5-Minute Assessment Demo Script

**Target Duration:** ~4:30 – 5:00 minutes  
**Pre-Demo Checklist:**
1. Open Postman with [FuelRoute.postman_collection.json](FuelRoute.postman_collection.json) (configured for `https://api.fuelroute.15.206.76.196.sslip.io/api/v1`, or `http://localhost:8000/api/v1` locally).
2. Open Chrome at `https://fuelroute.15.206.76.196.sslip.io/planner`.

---

## 0:00 – 0:45 | Project & Architecture Overview

- **Show:** GitHub repo (`README.md`, `backend/apps/`, `frontend/src/`).
- **Explain:**
  - FuelRoute is a unified monorepo built with **Django 6.1 + DRF + PostgreSQL 16** and **React + Tailwind + Leaflet/OpenStreetMap**.
  - Decoupled modular monolith:
    - `apps/stations`: Cleans and imports `7,505` U.S. OPIS records (`8,151` raw rows), enriches `100%` of stations via GeoNames U.S. coordinates + Nominatim cache, and matches stations in `1` SQL bounding-box query.
    - `apps/routing`: HeiGIT Pelias + OpenRouteService integration (`boundary.country=US`) backed by a shared PostgreSQL `DatabaseCache`.
    - `apps/optimization`: Pure-Python Dijkstra fuel-stop solver.
    - `apps/api`: Orchestration layer exposing `POST /api/v1/routes/plan/`.

---

## 0:45 – 2:00 | Live Postman Demonstration (`POST /api/v1/routes/plan/`)

- **Action:**
  1. Send `GET /api/v1/health/` to verify live PostgreSQL connectivity (`"database": "connected"`).
  2. Send `POST /api/v1/routes/plan/` for `"New York, NY, USA"` → `"Chicago, IL, USA"` (and optionally `"Dallas, TX, USA"` → `"Denver, CO, USA"`).
- **Highlight in Response:**
  - `route`: Distance, duration, and full GeoJSON `LineString` geometry.
  - `vehicle`: `500`-mile max range, `10` MPG, `50`-gallon tank.
  - `fuel_stops`: Travel-ordered optimal stops with `mile_marker`, `price_per_gallon`, `gallons_purchased`, `cost_usd`, and `distance_from_route_miles`.
  - `fuel_summary`: `total_fuel_consumed_gallons`, `total_fuel_purchased_gallons`, `total_fuel_cost_usd`, and `stops_count`.
  - Re-send the identical request to demonstrate shared PostgreSQL `DatabaseCache` (`0` upstream ORS calls across Gunicorn workers).

---

## 2:00 – 3:15 | Optimization Algorithm & Performance

- **Show:** `backend/apps/optimization/services.py` and `backend/apps/stations/services/corridor_matching.py`.
- **Explain:**
  - **Corridor Matching (1 SQL query):** Indexed `(latitude, longitude)` bounding-box filter + local tangent-plane projection and Haversine geodesic distance.
  - **Fuel Optimization:** Shortest-path dynamic programming (Dijkstra over `(station_index, remaining_fuel_miles)`):
    - Never recommends an unreachable station (`> 500`-mi gap raises `HTTP 422`).
    - Supports **partial refueling**, buying exact deficits before cheaper downstream stations or filling up at cheap stops before pricier stretches.
    - Returns `0` stops on `<= 500`-mile routes.

---

## 3:15 – 4:15 | Live Frontend Map Demonstration

- **Action:** Switch to `https://fuelroute.15.206.76.196.sslip.io/planner`.
  1. Click a preset or enter Start/Destination and click **Calculate Route**.
  2. Show the 4 KPI summary cards, Leaflet map polyline (`A` → numbered stops → `B`), and interactive **Refueling Itinerary** panel.
  3. Click any stop in the itinerary or map to open its fuel price and cost popup.

---

## 4:15 – 5:00 | Assumptions, Tests & Wrap-Up

- **Explain explicitly:**
  - **Assumptions:** Vehicle departs with a full `50`-gallon (`500`-mile) tank and targets `0` excess fuel on arrival; `distance_from_route_miles` is straight-line geodesic proximity rather than highway exit detour distance.
  - **Verification:** Automated Django unit tests (mocked HTTP) + PostgreSQL CI + Vite production build, deployed cleanly via Docker Compose + GitHub Actions.
