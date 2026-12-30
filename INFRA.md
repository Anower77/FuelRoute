# FuelRoute Infrastructure, Docker & CI/CD

## 1. Environments & Containers

### Local Development (`docker-compose.yml`)
- **`db`**: `postgres:16-alpine` on port `5432` (`fuelroute_postgres_data` volume)
- **`backend`** (`--profile app`): `backend/Dockerfile` (`python:3.12-slim` + Django `runserver`) on port `8000`
- **`frontend`** (`--profile app`): `frontend/Dockerfile` (`node:24-alpine` + Vite dev server) on port `5173`

### Production (`docker-compose.prod.yml`, project `fuelroute-prod`)
- **`db`**: `postgres:16-alpine` (`fuelroute_prod_pgdata` volume, internal network port `5432` only)
- **`backend`**: `anower77/fuelroute:backend` (`backend/Dockerfile.prod` — `collectstatic --noinput` at build time, `migrate --noinput && gunicorn config.wsgi:application --workers 3` at startup, WhiteNoise static serving, host port `8001` → `8000`, mounts `./data:/data:ro`)
- **`frontend`**: `anower77/fuelroute:frontend` (`frontend/Dockerfile.prod` + `frontend/nginx.conf` — multi-stage Vite build served by `nginx:1.27-alpine`, host port `8085` → `80`, proxying `/api/` → `http://backend:8000`)

---

## 2. Reverse Proxy & Live Domains (`15.206.76.196`)

The production EC2 host runs `lunchbari-prod-caddy-1` (`caddy:2-alpine`) on ports `80` and `443`.  
FuelRoute appends a managed `# BEGIN FUELROUTE` … `# END FUELROUTE` block to `/home/ubuntu/app/Caddyfile`:

- **`https://fuelroute.15.206.76.196.sslip.io`** → `172.18.0.1:8085` (Nginx SPA)
- **`https://api.fuelroute.15.206.76.196.sslip.io`** → `172.18.0.1:8001` (Django + Gunicorn + Admin static files)

Ports `8001` and `8085` avoid conflicting with the existing `lunchbari` service on port `8000`.

---

## 3. CI/CD Pipeline (`.github/workflows/ci-cd.yml`)

Triggered on `push` / `pull_request` to `main` and `workflow_dispatch`:
1. **`test`**: Starts PostgreSQL 16, runs `manage.py check` + all 43 Django tests, then runs `npm ci`, `npm run lint` (`oxlint`), and `npm run build`.
2. **`build-and-push`** (`main` only): Builds and pushes `anower77/fuelroute:backend`, `anower77/fuelroute:frontend`, and commit-SHA tags to Docker Hub (`VITE_API_BASE_URL=https://${BACKEND_DOMAIN}/api/v1`).
3. **`deploy`** (`main` only): SSHes into `/home/ubuntu/FuelRoute`, updates `main`, refreshes `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, and `DJANGO_CSRF_TRUSTED_ORIGINS` in `backend/.env`, updates the `# BEGIN FUELROUTE` Caddy block, pulls & restarts `docker-compose.prod.yml`, runs `migrate --noinput`, reloads Caddy, and verifies `/api/v1/health/`.

### Required GitHub Secrets & Variables

| Kind | Name | Purpose |
| --- | --- | --- |
| Secret | `DOCKERHUB_USERNAME` | Docker Hub username (`anower77`) |
| Secret | `DOCKERHUB_TOKEN` | Docker Hub Read/Write access token |
| Secret | `SERVER_HOST` | Server IP (`15.206.76.196`) |
| Secret | `SERVER_USER` | SSH username (`ubuntu`) |
| Secret | `SERVER_SSH_KEY` | Private `.pem` SSH key (never committed to Git) |
| Variable | `FRONTEND_DOMAIN` | Public frontend domain (`fuelroute.15.206.76.196.sslip.io`) |
| Variable | `BACKEND_DOMAIN` | Public backend API/Admin domain (`api.fuelroute.15.206.76.196.sslip.io`) |

---

## 4. Environment Variables Summary

- **Required in production (`backend/.env`):** `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `CORS_ALLOWED_ORIGINS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `ORS_API_KEY`.
- **Optional tuning:** `ORS_BASE_URL` (`https://api.heigit.org/openrouteservice`), `ORS_GEOCODE_URL` (`https://api.heigit.org/pelias/v1/search`), `ORS_PROFILE`, `ORS_TIMEOUT_SECONDS`, `ROUTING_GEOCODE_CACHE_TTL`, `ROUTING_ROUTE_CACHE_TTL`, `DEFAULT_CORRIDOR_MILES` (`5.0`), `MAX_CORRIDOR_MILES` (`50.0`), `VEHICLE_MAX_RANGE_MILES` (`500.0`), `VEHICLE_FUEL_EFFICIENCY_MPG` (`10.0`).
- **Frontend (`frontend/.env`):** `VITE_API_BASE_URL` (public URL only; never store secrets in `VITE_*`).
