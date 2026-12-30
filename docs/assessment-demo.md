# FuelRoute — 5-Minute Assessment Demo Script

**Target Duration:** ~4:30 – 5:00 minutes  
**Pre-Demo Checklist:**
1. Ensure Docker containers or local servers are running (`docker compose --profile app up -d` or `manage.py runserver` + `npm run dev`).
2. Ensure `ORS_API_KEY` is configured in `backend/.env` and stations along your demo route are geocoded (e.g., `python manage.py geocode_fuel_stations --limit 25` or seeded sample).
3. Have Postman open with `docs/FuelRoute.postman_collection.json` and Chrome open at `http://localhost:5173/planner`.

---

## 0:00 – 0:45 | Project & Architecture Overview

- **Show:** Repository root (`README.md`, `backend/apps/`, `frontend/src/`).
- **Explain:**
  - FuelRoute is a unified monorepo using **Django REST Framework + PostgreSQL** on the backend and **React + Tailwind + Leaflet/OpenStreetMap** on the frontend.
  - Clean separation of concerns:
    - `apps/stations`: OPIS CSV cleaning/import (`7,505` U.S. records from `8,151` raw rows), `GeocodingCache`, and geospatial corridor matching.
    - `apps/routing`: OpenRouteService integration (`boundary.country=US`), GeoJSON geometry preservation, and independent geocode/route caching.
    - `apps/optimization`: Pure-Python fuel-stop optimizer.
    - `apps/api`: Composition layer exposing `POST /api/v1/routes/plan/`.

---

## 0:45 – 2:00 | Live Postman Demonstration (`POST /api/v1/routes/plan/`)

- **Action:**
  1. Send `GET http://localhost:8000/api/v1/health/` to show PostgreSQL connectivity (`"database": "connected"`).
  2. Send `POST http://localhost:8000/api/v1/routes/plan/` with:
     ```json
     {
       "start": "New York, NY, USA",
       "finish": "Chicago, IL, USA",
       "corridor_miles": 5.0
     }
     ```
- **Highlight in Response:**
  - `route`: Distance (`~789` miles), duration, and complete GeoJSON `LineString` geometry.
  - `vehicle`: `500`-mile max range, `10` MPG, `50`-gallon tank.
  - `fuel_stops`: Ordered travel stops with `stop_number`, `mile_marker`, `price_per_gallon`, `gallons_purchased`, `cost_usd`, and `distance_from_route_miles`.
  - `fuel_summary`: `total_fuel_consumed_gallons`, `total_fuel_purchased_gallons`, `total_fuel_cost_usd`, `stops_count`.
  - Re-send the exact same request to show instant cached response (`0` external OpenRouteService calls).

---

## 2:00 – 3:15 | Optimization Algorithm & Performance

- **Show:** `backend/apps/optimization/services.py` and `backend/apps/stations/services/corridor_matching.py`.
- **Explain:**
  - **Corridor Matching (1 DB query):** Uses PostgreSQL's `(latitude, longitude)` index for bounding-box pre-filtering, then local tangent-plane projection and Haversine geodesic distance (never raw degree math) to compute distance off route and mile marker.
  - **Fuel Optimization:** Uses shortest-path dynamic programming (Dijkstra over discrete tank states `(station_index, remaining_fuel_miles)`):
    - Never selects an unreachable station (`> 500` mi gap raises `422 InfeasibleRouteError`).
    - Supports **partial refueling**—buying only enough fuel to reach a cheaper downstream station, or filling up at a cheap station before an expensive stretch.
    - Avoids unnecessary stops on routes `<= 500` miles (`0` stops).

---

## 3:15 – 4:15 | Live Frontend Map Demonstration

- **Action:** Switch to `http://localhost:5173/planner`.
  1. Enter `Start Location` and `Destination`, select `5 miles` corridor, and click **Calculate Route**.
  2. Point out the 4 summary cards (**Route Summary**, **Fuel Consumption**, **Recommended Stops**, **Total Estimated Fuel Cost**).
  3. Inspect the Leaflet + OpenStreetMap map: route polyline, Start (`A`), Destination (`B`), and numbered fuel stop markers (`1`, `2`, ...).
  4. Click a numbered marker to display its popup (station name, address, price/gal, gallons purchased, stop cost, mile marker, distance off route) and scroll to the ordered table below.

---

## 4:15 – 5:00 | Assumptions, Limitations & Wrap-up

- **Explain explicitly:**
  - **Assumptions:** Vehicle departs with a full 50-gallon (`500`-mile) tank and optimizes en-route partial refueling to arrive with `0` excess fuel.
  - **Limitations:**
    1. `distance_from_route_miles` is straight-line geodesic distance, not road detour distance.
    2. Public Nominatim rate limits (`>= 1.1s/req`) meant only a small sample of the `7,505` stations were geocoded in Phase 2; full enrichment uses a self-hosted/commercial geocoder via env config.
    3. Default `LocMemCache` is per-process and can be swapped to Redis/DatabaseCache in production.
  - Mention `43` automated Django tests (with mocked external HTTP) and clean `vite build`.
