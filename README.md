# FuelRoute

U.S. road-trip planning and minimum-cost fuel optimization built with **Django REST Framework**, **PostgreSQL**, and **React + Leaflet (OpenStreetMap)**.

- **Frontend Map:** https://fuelroute.15.206.76.196.sslip.io/planner
- **API Health:** https://api.fuelroute.15.206.76.196.sslip.io/api/v1/health/
- **Django Admin:** https://api.fuelroute.15.206.76.196.sslip.io/admin/

---

## System Overview

```mermaid
flowchart LR
    User["User Browser (React + Leaflet)"] -->|HTTPS| Caddy["Caddy TLS Proxy"]
    Caddy -->|"/"| Nginx["Nginx SPA (:8085)"]
    Caddy -->|"/api/* & /admin/*"| API["Django + Gunicorn (:8001)"]

    subgraph Backend["Modular Monolith (apps/api)"]
        Routing["apps.routing (ORS + Cache)"]
        Stations["apps.stations (Corridor GIS)"]
        Opt["apps.optimization (Dijkstra DP)"]
    end

    API --> Routing
    API --> Stations
    API --> Opt
    Routing -->|HTTPS| ORS["HeiGIT Pelias & OpenRouteService"]
    Stations -->|SQL BBox| DB[("PostgreSQL 16 (7,505 Stations)")]
```

---

## Stack

- **Backend:** Python 3.12, Django 6.1, DRF, Gunicorn, WhiteNoise, `psycopg` 3
- **Database:** PostgreSQL 16 (`stations_fuel_station`, `stations_geocoding_cache`)
- **Frontend:** React 19, Vite 8, Tailwind CSS v4, Leaflet + OpenStreetMap
- **Infra:** Docker Compose, Caddy TLS, GitHub Actions CI/CD

---

## Quick Start

```bash
# 1. Configure environment
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
# Set ORS_API_KEY in backend/.env

# 2. Start PostgreSQL & import station CSV
docker compose up -d db
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py import_fuel_stations ../data/fuel-prices-for-be-assessment.csv
python manage.py geocode_fuel_stations --limit 5

# 3. Start API & Frontend
.venv/bin/python manage.py runserver          # http://localhost:8000
cd ../frontend && npm install && npm run dev # http://localhost:5173/planner
```

All-container dev mode: `docker compose --profile app up -d --build`.

---

## Primary Endpoint & Checks

```bash
curl -s -X POST https://api.fuelroute.15.206.76.196.sslip.io/api/v1/routes/plan/ \
  -H "Content-Type: application/json" \
  -d '{"start": "New York, NY, USA", "finish": "Chicago, IL, USA", "corridor_miles": 5}'
```

```bash
# Backend tests (43 tests, HTTP mocked)
cd backend && .venv/bin/python manage.py check && .venv/bin/python manage.py test -v 2

# Frontend lint & build
cd frontend && npm run lint && npm run build
```

---

## Documentation

| Document | Focus |
| --- | --- |
| [API-Documentation/](API-Documentation/README.md) | Endpoint diagrams, schemas, and error codes |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Topology, app boundaries, and caching flows |
| [DLD.md](DLD.md) | Sequence diagrams, corridor projection, and DP solver |
| [DATABASE.md](DATABASE.md) | ER diagram, PostgreSQL indexes, and CSV pipeline |
| [INFRA.md](INFRA.md) | Production network, Caddy TLS, and CI/CD pipeline |
| [docs/assessment-demo.md](docs/assessment-demo.md) | 5-minute demo walkthrough |
| [docs/data-quality-report.md](docs/data-quality-report.md) | OPIS CSV inspection statistics |
| [docs/FuelRoute.postman_collection.json](docs/FuelRoute.postman_collection.json) | Postman collection |
