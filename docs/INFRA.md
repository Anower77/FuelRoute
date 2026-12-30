# FuelRoute Infrastructure, Docker & CI/CD

## 1. Production Server Topology (`15.206.76.196`)

```mermaid
flowchart TD
    classDef ext fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef edge fill:#e0f2fe,stroke:#0284c7,color:#0f172a
    classDef app fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef db fill:#eff6ff,stroke:#2563eb,color:#0f172a
    classDef peer fill:#f8fafc,stroke:#94a3b8,color:#334155

    Internet["Internet Traffic (HTTPS 443)"]:::ext --> Caddy["lunchbari-prod-caddy-1 (TLS)"]:::edge

    Caddy -->|"fuelroute.*.sslip.io"| FE["fuelroute-prod-frontend (:8085)"]:::app
    Caddy -->|"api.fuelroute.*.sslip.io"| BE["fuelroute-prod-backend (:8001)"]:::app
    Caddy -.->|"Co-tenant"| Peer["lunchbari-prod-api (:8000)"]:::peer

    FE -->|"/api/* Proxy"| BE
    BE -->|"psycopg 3"| PG[("fuelroute-prod-postgres (:5432)")]:::db
```

---

## 2. CI/CD Pipeline (`.github/workflows/ci-cd.yml`)

```mermaid
flowchart TD
    classDef trig fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef job fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef img fill:#e0f2fe,stroke:#0284c7,color:#0f172a
    classDef srv fill:#eff6ff,stroke:#2563eb,color:#0f172a

    Push["Push / PR to main"]:::trig --> Test["1. Test Job (Django + Vite)"]:::job
    Test -->|"main branch only"| Build["2. Build & Push (Docker Hub)"]:::img

    Build --> BEImg["anower77/fuelroute:backend"]:::img
    Build --> FEImg["anower77/fuelroute:frontend"]:::img

    BEImg --> Deploy["3. SSH Deploy to EC2"]:::srv
    FEImg --> Deploy
    Deploy --> Verify["Migrate + Caddy Reload + /health/"]:::job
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
| Kind | Name | Purpose |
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
