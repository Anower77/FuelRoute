# FuelRoute

U.S. road-trip planning and minimum-cost fuel optimization built with **Django REST Framework**, **PostgreSQL**, and **React + Leaflet (OpenStreetMap)**.

- **Frontend Map:** https://fuelroute.15.206.76.196.sslip.io/planner
- **API Health:** https://api.fuelroute.15.206.76.196.sslip.io/api/v1/health/
- **Django Admin:** https://api.fuelroute.15.206.76.196.sslip.io/admin/

---

## System Overview

```mermaid
flowchart TD
    classDef client fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef edge fill:#e0f2fe,stroke:#0284c7,color:#0f172a
    classDef app fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef db fill:#eff6ff,stroke:#2563eb,color:#0f172a
    classDef ext fill:#fffbeb,stroke:#d97706,color:#0f172a

    User["User Browser (React + Leaflet)"]:::client -->|"HTTPS"| Caddy["Caddy TLS Proxy"]:::edge
    Caddy -->|"Web UI"| Nginx["Nginx SPA :8085"]:::edge
    Caddy -->|"API & Admin"| API["Django + Gunicorn :8001"]:::app

    API --> Routing["apps.routing"]:::app
    API --> Stations["apps.stations"]:::app
    API --> Opt["apps.optimization"]:::app

    Routing -->|"HTTPS"| ORS["HeiGIT Pelias & ORS"]:::ext
    Stations -->|"SQL BBox"| DB[("PostgreSQL 16 (7,505 Stations)")]:::db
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
python manage.py enrich_station_coordinates ../data/us_city_coordinates.csv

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
| [docs/HLD.md](docs/HLD.md) | High-Level Design diagrams and design decisions |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System topology, app boundaries, and caching flows |
| [docs/DFD.md](docs/DFD.md) | Level 0, 1 & 2 Data Flow Diagrams |
| [docs/DATABASE.md](docs/DATABASE.md) | ER diagram, PostgreSQL indexes, and CSV pipeline |
| [docs/INFRA.md](docs/INFRA.md) | Production network, Caddy TLS, and CI/CD pipeline |
| [docs/speech.md](docs/speech.md) | Loom video speech script and assessment scoring guide |
| [docs/assessment-demo.md](docs/assessment-demo.md) | 5-minute demo checklist |
| [docs/data-quality-report.md](docs/data-quality-report.md) | OPIS CSV inspection statistics |
| [docs/FuelRoute.postman_collection.json](docs/FuelRoute.postman_collection.json) | Postman collection |
