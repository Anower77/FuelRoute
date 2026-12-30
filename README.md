# FuelRoute

A U.S. road-trip planning and fuel-cost optimization application built with **Django REST Framework + PostgreSQL** and **React + Vite + Tailwind CSS + Leaflet (OpenStreetMap)**.

Given any U.S. origin and destination, FuelRoute computes the driving route via OpenRouteService, matches nearby fuel stations from `7,505` cleaned OPIS records, and finds the minimum-cost sequence of reachable refueling stops within a `500`-mile vehicle range (`10` MPG).

---

## Live Deployment

- **Frontend Map UI:** https://fuelroute.15.206.76.196.sslip.io/planner
- **Backend API Health:** https://api.fuelroute.15.206.76.196.sslip.io/api/v1/health/
- **Django Admin:** https://api.fuelroute.15.206.76.196.sslip.io/admin/

---

## Tech Stack

- **Backend:** Python 3.12, Django 6.1, Django REST Framework, Gunicorn, WhiteNoise, `psycopg` 3
- **Database:** PostgreSQL 16
- **Routing / Geocoding:** HeiGIT OpenRouteService & Pelias (`/pelias/v1/search`, `/openrouteservice/v2/directions/driving-car/geojson`), Nominatim (offline station sample)
- **Frontend:** React 19, Vite 8, Tailwind CSS v4, Leaflet + OpenStreetMap
- **DevOps:** Docker, Docker Compose, Caddy TLS, GitHub Actions CI/CD

---

## Quick Start (Local Development)

### 1. Configure Environment
```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
# Add your OpenRouteService API key (ORS_API_KEY) to backend/.env
```

### 2. Start PostgreSQL & Import Station Data
```bash
docker compose up -d db
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py import_fuel_stations ../data/fuel-prices-for-be-assessment.csv
python manage.py geocode_fuel_stations --limit 5
```

### 3. Run Backend & Frontend
```bash
# Terminal 1 (backend/)
.venv/bin/python manage.py runserver

# Terminal 2 (frontend/)
cd frontend && npm install && npm run dev
```
Open `http://localhost:5173/planner` (or run all dev containers with `docker compose --profile app up -d --build`).

---

## Primary API Endpoint

`POST /api/v1/routes/plan/`

```bash
curl -X POST https://api.fuelroute.15.206.76.196.sslip.io/api/v1/routes/plan/ \
  -H "Content-Type: application/json" \
  -d '{"start": "New York, NY, USA", "finish": "Chicago, IL, USA", "corridor_miles": 5}'
```

Returns route GeoJSON geometry, distance/duration, vehicle assumptions (`500` mi range, `10` MPG, `50` gal tank), ordered `fuel_stops`, `total_fuel_consumed_gallons`, and `total_fuel_cost_usd`.

---

## Testing

```bash
# Backend (43 tests, external HTTP mocked)
cd backend && .venv/bin/python manage.py check && .venv/bin/python manage.py test -v 2

# Frontend lint & production build
cd frontend && npm run lint && npm run build
```

---

## Documentation Index

| Document | Contents |
| --- | --- |
| [API-Documentation/](API-Documentation/README.md) | Endpoint specs, request/response schemas, error codes |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System topology, decoupled apps, caching & assumptions |
| [DLD.md](DLD.md) | Low-level module specs, corridor projection math, DP solver |
| [DATABASE.md](DATABASE.md) | PostgreSQL schema, indexes, constraints, CSV cleaning stats |
| [INFRA.md](INFRA.md) | Dockerfiles, Compose stacks, Caddy TLS, CI/CD secrets |
| [docs/assessment-demo.md](docs/assessment-demo.md) | 5-minute assessment demo script |
| [docs/data-quality-report.md](docs/data-quality-report.md) | Complete OPIS CSV inspection report |
| [docs/FuelRoute.postman_collection.json](docs/FuelRoute.postman_collection.json) | Ready-to-import Postman collection |
