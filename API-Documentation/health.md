# `GET /api/v1/health/`

Checks API process availability and verifies PostgreSQL connectivity by executing `SELECT 1;`.

---

## Request

```bash
curl -s https://api.fuelroute.15.206.76.196.sslip.io/api/v1/health/
```

---

## Responses

### `200 OK` (Healthy)

```json
{
  "status": "ok",
  "service": "fuelroute-backend",
  "database": "connected"
}
```

### `503 Service Unavailable` (Database Unreachable)

```json
{
  "status": "degraded",
  "service": "fuelroute-backend",
  "database": "disconnected"
}
```
