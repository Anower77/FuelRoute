# FuelRoute

FuelRoute is a U.S. fuel-cost optimization and road-trip planning application built as a single-repository monorepo with a **Django REST Framework + PostgreSQL** backend and a **React + Vite + Tailwind CSS + Leaflet (OpenStreetMap)** frontend.

> **Current Stage:** Phase 4 (Geospatial Route-Corridor Station Matching + Live Leaflet Map Visualization). Fuel-stop optimization and total fuel cost calculation remain deferred to Phase 5.

---

## Project Structure

```text
FuelRoute/
├── backend/
│   ├── config/              # Django settings, root URLs, ASGI/WSGI
│   ├── apps/
│   │   ├── stations/        # FuelStation & GeocodingCache models, cleaning, geocoding, CLI commands
│   │   ├── routing/         # OpenRouteService provider, caching, and route API (Phase 3)
│   │   ├── optimization/    # Fuel-cost optimization domain app (Phase 4+)
│   │   └── api/             # REST API endpoints (/api/v1/health/, /api/v1/routes/)
│   ├── Dockerfile
│   ├── manage.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/                # React + Vite + Tailwind + Leaflet application shell
├── data/
│   ├── fuel-prices-for-be-assessment.csv
│   └── README.md
├── docs/
│   ├── architecture.md      # System architecture, DB design & geocoding strategy
│   └── data-quality-report.md
├── docker-compose.yml       # PostgreSQL 16 (+ optional full-stack dev profile)
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Python** 3.12+
- **Node.js** 20+ (tested on Node v24) & **npm**
- **Docker & Docker Compose** (for PostgreSQL 16, or a local PostgreSQL 16+ instance)
- **Git**

---

## Setup Instructions

### 1. Start PostgreSQL with Docker Compose

From the repository root (`FuelRoute/`):

```bash
docker compose up -d db
docker compose ps
```

*(Optional)* To run PostgreSQL, Django, and React inside Docker containers:

```bash
docker compose --profile app up --build
```

---

### 2. Backend Setup (`backend/`)

Create environment variables from the template:

```bash
cp backend/.env.example backend/.env
```

Create and activate a virtual environment, install dependencies, and apply migrations:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
```

#### Import Fuel Station CSV Data (Phase 2)

Run the idempotent batch importer from `backend/`:

```bash
python manage.py import_fuel_stations ../data/fuel-prices-for-be-assessment.csv
```

Optional flags:
- `--batch-size 1000`: Adjust bulk insert batch size.
- `--report-json ../docs/import-report.json`: Write full cleaning & rejection details as JSON.

#### Geocode Stations (Offline Sample / Rate-Limited)

Never run uncontrolled bulk requests against public Nominatim servers. Use `--limit` for small permitted batches:

```bash
python manage.py geocode_fuel_stations --limit 5
```

Retry previously failed records or filter by state:

```bash
python manage.py geocode_fuel_stations --limit 10 --retry-failed --state TX
```

#### OpenRouteService API Key & Corridor Configuration (Phases 3–4)

Set your OpenRouteService API key and optional corridor defaults in `backend/.env` (never expose `ORS_API_KEY` in `frontend/.env`):

```env
ORS_API_KEY=your-openrouteservice-api-key
ORS_BASE_URL=https://api.openrouteservice.org
ORS_PROFILE=driving-car
ORS_TIMEOUT_SECONDS=15.0
ROUTING_GEOCODE_CACHE_TTL=604800
ROUTING_ROUTE_CACHE_TTL=3600
DEFAULT_CORRIDOR_MILES=5.0
MAX_CORRIDOR_MILES=50.0
```

Calculate a U.S. driving route and return nearby fuel stations within the corridor:

```bash
curl -X POST http://localhost:8000/api/v1/routes/calculate/ \
  -H "Content-Type: application/json" \
  -d '{"start": "Big Cabin, OK", "finish": "Fort Smith, AR", "corridor_miles": 5}'
```

#### Run Backend Server & Tests

```bash
python manage.py runserver
python manage.py test
```

Health check endpoint: `GET http://localhost:8000/api/v1/health/`

---

### 3. Frontend Setup (`frontend/`)

```bash
cp frontend/.env.example frontend/.env
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173`. Open `http://localhost:5173/planner` to calculate routes and explore matching fuel stations on the interactive Leaflet + OpenStreetMap view.

To lint and build the frontend:

```bash
cd frontend
npm run lint
npm run build
```

---

## Documentation

- [Architecture & Data Model Design](docs/architecture.md)
- [CSV Data Quality Report](docs/data-quality-report.md)
