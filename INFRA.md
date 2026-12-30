# FuelRoute Infrastructure, Docker & CI/CD

## 1. Production Server Topology (`15.206.76.196`)

```mermaid
flowchart LR
    User["Internet (HTTPS :443)"] --> Caddy["lunchbari-prod-caddy-1 (TLS Proxy)"]

    subgraph EC2["Ubuntu EC2 Host (/home/ubuntu/FuelRoute)"]
        Caddy -->|"fuelroute.15.206.76.196.sslip.io"| FE["fuelroute-prod-frontend (172.18.0.1:8085 -> :80 Nginx)"]
        Caddy -->|"api.fuelroute.15.206.76.196.sslip.io"| BE["fuelroute-prod-backend (172.18.0.1:8001 -> :8000 Gunicorn)"]
        Caddy -.->|"Existing co-tenant (:8000)"| Other["lunchbari-prod-api-server-1"]

        FE -->|"/api/* proxy"| BE
        BE -->|"psycopg3 (:5432)"| PG[("fuelroute-prod-postgres (internal network)")]
        Static["WhiteNoise Static Assets (/admin & DRF)"] --- BE
    end
```

---

## 2. CI/CD Deployment Pipeline (`.github/workflows/ci-cd.yml`)

```mermaid
flowchart LR
    Trigger["Push / PR to main"] --> Test

    subgraph Test["1. Test Job"]
        T1["Postgres 16 service"] --> T2["manage.py check + 43 tests"]
        T2 --> T3["npm ci + oxlint + vite build"]
    end

    Test -->|"main branch only"| Build

    subgraph Build["2. Build & Push (Docker Hub)"]
        B1["Build backend (collectstatic)"] --> B3["Push anower77/fuelroute:backend + sha"]
        B2["Build frontend (VITE_API_BASE_URL)"] --> B4["Push anower77/fuelroute:frontend + sha"]
    end

    Build --> Deploy

    subgraph Deploy["3. Deploy Job (SSH)"]
        D1["Sync repo & backend/.env domains"] --> D2["Update # BEGIN FUELROUTE block in Caddyfile"]
        D2 --> D3["docker compose pull & up -d"]
        D3 --> D4["manage.py migrate + Caddy reload + /health/ check"]
    end
```

---

## 3. Container Stacks

| Stack | Compose File | Services & Ports |
| --- | --- | --- |
| **Local Dev** | `docker-compose.yml` | `db` (`5432`), `backend` (`8000`, `--profile app`), `frontend` (`5173`, `--profile app`) |
| **Production** | `docker-compose.prod.yml` (`fuelroute-prod`) | `db` (`5432` internal), `backend` (`8001->8000`, mounts `./data:/data:ro`), `frontend` (`8085->80`) |

---

## 4. GitHub Secrets, Variables & Environment Config

### GitHub Repository Settings
| Kind | Name | Value / Purpose |
| --- | --- | --- |
| Secret | `DOCKERHUB_USERNAME` | Docker Hub username |
| Secret | `DOCKERHUB_TOKEN` | Docker Hub Read/Write token |
| Secret | `SERVER_HOST` | `15.206.76.196` |
| Secret | `SERVER_USER` | `ubuntu` |
| Secret | `SERVER_SSH_KEY` | Private SSH `.pem` key (never commit to Git) |
| Variable | `FRONTEND_DOMAIN` | `fuelroute.15.206.76.196.sslip.io` |
| Variable | `BACKEND_DOMAIN` | `api.fuelroute.15.206.76.196.sslip.io` |

### Server Environment Variables
- **Required (`backend/.env`):** `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `CORS_ALLOWED_ORIGINS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `ORS_API_KEY`.
- **Optional Tuning (`backend/.env`):** `ORS_BASE_URL`, `ORS_GEOCODE_URL`, `ORS_PROFILE`, `ORS_TIMEOUT_SECONDS`, `ROUTING_GEOCODE_CACHE_TTL`, `ROUTING_ROUTE_CACHE_TTL`, `DEFAULT_CORRIDOR_MILES` (`5.0`), `MAX_CORRIDOR_MILES` (`50.0`), `VEHICLE_MAX_RANGE_MILES` (`500.0`), `VEHICLE_FUEL_EFFICIENCY_MPG` (`10.0`).
- **Frontend Build (`frontend/.env`):** `VITE_API_BASE_URL` (public API URL only).
