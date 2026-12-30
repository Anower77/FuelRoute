# FuelRoute

**FuelRoute** is a U.S. fuel-cost optimization and road-trip planning application built as a unified monorepo with a **Django REST Framework + PostgreSQL** backend and a **React + Vite + Tailwind CSS + Leaflet (OpenStreetMap)** frontend.

Given any U.S. origin and destination, FuelRoute resolves locations via OpenRouteService, computes the driving route geometry, identifies nearby fuel stations from an OPIS dataset of 7,505 cleaned U.S. station records, and calculates the minimum-cost sequence of reachable refueling stops within a 500-mile vehicle range (10 MPG).

---

## 1. Features

- **OPIS CSV Ingestion & Data Cleaning:** Validates, normalizes, deduplicates exact duplicates, excludes non-U.S. records, and batch-imports `FuelStation` rows idempotently into PostgreSQL.
- **Rate-Limited Offline Station Enrichment:** Cache-backed `GeocodingCache` and `geocode_fuel_stations` management command avoiding duplicate provider requests.
- **OpenRouteService Routing Integration:** Server-side U.S. geocoding (`boundary.country=US`) and driving route calculation (`POST /v2/directions/driving-car/geojson`) with independent geocode and route caching.
- **Geospatial Corridor Matching:** PostgreSQL `(latitude, longitude)` bounding-box pre-filtering paired with local metric tangent-plane projection and Haversine distance/mile-marker computation.
- **Minimum-Cost Fuel-Stop Optimization:** Exact discrete-state Dijkstra shortest-path optimizer over partial-refueling tank states (`500` mi range, `10` MPG, `50` gal tank).
- **Interactive Map UI:** Leaflet + OpenStreetMap route visualization showing route polyline, start/destination pins, numbered recommended fuel stop markers with interactive popups, and a complete cost breakdown.

---

## 2. Architecture Overview

FuelRoute uses a single-repository modular monolith architecture:
- **`apps.stations`**: `FuelStation` & `GeocodingCache` models, CSV cleaning/import, offline geocoding, and corridor matching (`find_stations_along_route`).
- **`apps.routing`**: Provider-abstracted OpenRouteService client (`OpenRouteServiceProvider`), U.S. validation, and cached `RouteCalculationService` (decoupled from `stations` and `optimization`).
- **`apps.optimization`**: Pure-Python `optimize_fuel_stops` engine (decoupled from Django views and ORM).
- **`apps.api`**: Composition layer exposing `GET /api/v1/health/`, `POST /api/v1/routes/calculate/`, and `POST /api/v1/routes/plan/`.
- **`frontend/`**: React + Vite SPA communicating strictly via REST JSON APIs with zero backend secrets in client code.

See [docs/architecture.md](docs/architecture.md) for full architecture diagrams and design notes, and [docs/data-quality-report.md](docs/data-quality-report.md) for the CSV inspection report.

---

## 3. Technology Stack

- **Backend:** Python 3.12, Django 6.1.4, Django REST Framework 3.18.3, `django-cors-headers`, `psycopg` 3, `python-dotenv`
- **Database:** PostgreSQL 16
- **External Routing/Geocoding:** OpenRouteService (`/geocode/search` & `/v2/directions/driving-car/geojson`), OpenStreetMap Nominatim (offline station sample)
- **Frontend:** React 19, Vite 8, Tailwind CSS v4, React Router v7, Leaflet + React-Leaflet + OpenStreetMap tiles
- **Containers:** Docker & Docker Compose (`db`, `backend`, `frontend`)

---

## 4. Repository Structure

```text
FuelRoute/
├── backend/
│   ├── config/              # Django settings, root URLs, ASGI/WSGI
│   ├── apps/
│   │   ├── api/             # REST endpoints & cross-app composition services
│   │   ├── stations/        # FuelStation, GeocodingCache, CSV import, geocoding, corridor match
│   │   ├── routing/         # OpenRouteService provider, caching, exceptions
│   │   └── optimization/    # Optimal fuel-stop DP/Dijkstra algorithm
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── manage.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/      # Layout, Navbar, HealthBadge, MapPreview, RouteMap
│   │   ├── pages/           # LandingPage, TripPlannerPage, StatusPage
│   │   ├── services/        # apiClient, healthService, routeService
│   │   ├── hooks/           # useHealthCheck
│   │   └── assets/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── package.json
│   └── .env.example
├── data/
│   ├── fuel-prices-for-be-assessment.csv
│   └── README.md
├── docs/
│   ├── architecture.md
│   ├── assessment-demo.md
│   ├── data-quality-report.md
│   └── FuelRoute.postman_collection.json
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## 5. Environment Setup

Copy the example environment templates:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
# Optional (only if customizing Docker Compose Postgres credentials/port):
cp .env.example .env
```

Key values to configure in `backend/.env`:
- **`ORS_API_KEY`**: Required for live route planning (`POST /api/v1/routes/plan/` and `/calculate/`). Obtain a free API key at <https://openrouteservice.org/dev/#/home>.
- **`DJANGO_SECRET_KEY`**: Generate a random key for shared/production environments.
- **`POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD`**: Keep aligned with root `.env` if customized in Docker Compose.
- **`DEFAULT_CORRIDOR_MILES`** (`5.0`), **`VEHICLE_MAX_RANGE_MILES`** (`500.0`), **`VEHICLE_FUEL_EFFICIENCY_MPG`** (`10.0`).

Never commit `.env` files or API keys.

---

## 6. Database Setup & Fuel Station CSV Import

Start PostgreSQL via Docker Compose:

```bash
docker compose up -d db
```

Apply migrations and import the provided OPIS fuel station dataset (from `backend/`):

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py import_fuel_stations ../data/fuel-prices-for-be-assessment.csv
```

To enrich a small permitted sample of station coordinates offline (respecting Nominatim's `>= 1.1s` rate limit):

```bash
python manage.py geocode_fuel_stations --limit 5
```

---

## 7. Running the Applications Locally

**Backend (`backend/`):**
```bash
cd backend
.venv/bin/python manage.py runserver
```
Backend runs at `http://localhost:8000`.

**Frontend (`frontend/`):**
```bash
cd frontend
npm install
npm run dev
```
Frontend runs at `http://localhost:5173`. Open `http://localhost:5173/planner` to plan routes on the live map.

---

## 8. Running with Docker Compose

Run PostgreSQL, Django, and React together inside containers:

```bash
docker compose --profile app up -d --build
```

Run migrations/imports inside the running backend container if starting from an empty database volume:

```bash
docker exec fuelroute-backend python manage.py migrate
docker exec fuelroute-backend python manage.py import_fuel_stations ../data/fuel-prices-for-be-assessment.csv
```

Stop containers:

```bash
docker compose --profile app down
```

---

## 9. API Documentation

Import [docs/FuelRoute.postman_collection.json](docs/FuelRoute.postman_collection.json) into Postman for ready-to-run requests.

### Endpoints

- `GET /api/v1/health/` — Service and PostgreSQL connectivity check.
- `POST /api/v1/routes/calculate/` — Route geometry + ordered nearby corridor stations.
- `POST /api/v1/routes/plan/` — **Primary endpoint**: full route, corridor stations, optimal fuel stops, fuel consumption, and total expenditure.

### Example Request (`POST /api/v1/routes/plan/`)

```json
{
  "start": "New York, NY, USA",
  "finish": "Chicago, IL, USA"
}
```

*(Optional fields: `"corridor_miles"` (default `5.0`), `"max_range_miles"` (default `500.0`), `"fuel_efficiency_mpg"` (default `10.0`).)*

### Example Response (`200 OK`)

```json
{
  "success": true,
  "corridor_miles": 5.0,
  "nearby_stations_count": 2,
  "route": {
    "start": { "address": "New York, NY, USA", "coordinates": [-74.006, 40.7128] },
    "finish": { "address": "Chicago, IL, USA", "coordinates": [-87.6298, 41.8781] },
    "distance_meters": 1270000.0,
    "distance_miles": 789.14,
    "duration_seconds": 26000.0,
    "duration_minutes": 433.33,
    "geometry": { "type": "LineString", "coordinates": [[-74.006, 40.7128], [-87.6298, 41.8781]] },
    "bbox": [-87.6298, 40.7128, -74.006, 42.8864]
  },
  "vehicle": {
    "fuel_efficiency_mpg": 10.0,
    "max_range_miles": 500.0,
    "tank_capacity_gallons": 50.0
  },
  "fuel_summary": {
    "total_fuel_consumed_gallons": 78.914,
    "total_fuel_purchased_gallons": 28.914,
    "total_fuel_cost_usd": 93.82,
    "stops_count": 2
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "station_id": 101,
      "opis_id": 500,
      "name": "EXAMPLE TRUCK STOP",
      "address": "I-80, EXIT 45",
      "city": "Clarion",
      "state": "PA",
      "coordinates": [-79.38, 41.21],
      "price_per_gallon": 3.0,
      "mile_marker": 200.0,
      "distance_from_route_miles": 0.42,
      "distance_from_previous_miles": 200.0,
      "gallons_purchased": 20.0,
      "cost_usd": 60.0
    }
  ],
  "assumptions": {
    "vehicle_max_range_miles": 500.0,
    "fuel_efficiency_mpg": 10.0,
    "tank_capacity_gallons": 50.0,
    "starting_fuel_state": "full_tank",
    "refueling_strategy": "optimal_partial_refueling",
    "ending_fuel_target_gallons": 0.0
  }
}
```

---

## 10. Fuel Optimization & Assumptions

- **Algorithm:** Exact shortest-path dynamic programming (Dijkstra over discrete optimal tank fuel levels `(station_idx, remaining_fuel_miles)`).
- **Vehicle defaults:** `500` miles maximum range, `10` MPG efficiency (`50`-gallon tank).
- **Starting & ending fuel:** Vehicle starts with a full 50-gallon (`500`-mile) tank and targets `0` remaining excess fuel at arrival. Routes `<= 500` miles require `0` refueling stops (`$0.00` en-route purchase).
- **Partial refueling:** At each stop, the optimizer buys either only enough fuel to reach the next cheaper reachable station / destination, or fills to 50 gallons when refilling at a cheap station lowers total trip cost.
- **Limitations:**
  - Station proximity (`distance_from_route_miles`) is straight-line geodesic distance from the route polyline, not driving detour distance.
  - Only stations with geocoded coordinates are eligible (`9` enriched in the Phase 2 public-Nominatim sample; remaining `7,496` require batch geocoding via a self-hosted/commercial provider).

---

## 11. Testing Instructions

**Backend (43 automated tests, external HTTP mocked):**
```bash
cd backend
.venv/bin/python manage.py check
.venv/bin/python manage.py test -v 2
```

**Frontend lint & production build:**
```bash
cd frontend
npm run lint
npm run build
```

---

## 12. Assessment Demo Script

See [docs/assessment-demo.md](docs/assessment-demo.md) for the five-minute Loom presentation script and demo sequence.

---

## 13. Production Docker & CI/CD Pipeline

### Production Images (`docker-compose.prod.yml`)

- **`anower77/fuelroute:backend`** ([backend/Dockerfile.prod](backend/Dockerfile.prod)): Python 3.12 + Django + Gunicorn (`3` workers), running migrations on startup.
- **`anower77/fuelroute:frontend`** ([frontend/Dockerfile.prod](frontend/Dockerfile.prod) + [frontend/nginx.conf](frontend/nginx.conf)): Multi-stage Vite build served by Nginx 1.27 Alpine, proxying `/api/` to `backend:8000` (port `8085` by default).

### GitHub Actions Workflow ([.github/workflows/ci-cd.yml](.github/workflows/ci-cd.yml))

1. **`test`:** Runs Django checks & all 43 tests against PostgreSQL 16 + `oxlint` & `vite build`.
2. **`build-and-push`:** Builds and pushes `anower77/fuelroute:backend` and `anower77/fuelroute:frontend` (plus commit SHA tags) on `main`.
3. **`deploy`:** Connects via SSH to `/home/ubuntu/FuelRoute`, updates `main`, pulls the new images, runs `docker compose -f docker-compose.prod.yml up -d`, applies migrations, and verifies `http://127.0.0.1:8085/api/v1/health/`.

Required GitHub Repository Secrets (**Settings → Secrets and variables → Actions → Secrets**):
- `DOCKERHUB_USERNAME` (e.g., `anower77`)
- `DOCKERHUB_TOKEN` (Docker Hub Personal Access Token with Read/Write permissions)
- `SERVER_HOST` (e.g., `15.206.76.196`)
- `SERVER_USER` (e.g., `ubuntu`)
- `SERVER_SSH_KEY` (contents of your private `.pem` SSH key — never commit `server.pem` to Git)

Required/Configurable GitHub Repository Variables (**Settings → Secrets and variables → Actions → Variables**):
- `FRONTEND_DOMAIN` (e.g., `fuelroute.15.206.76.196.sslip.io` or your custom frontend subdomain pointing to `15.206.76.196`)
- `BACKEND_DOMAIN` (e.g., `api.fuelroute.15.206.76.196.sslip.io` or your custom backend subdomain pointing to `15.206.76.196`)
