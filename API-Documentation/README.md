# FuelRoute REST API Documentation

**Base URL (Production):** `https://api.fuelroute.15.206.76.196.sslip.io/api/v1`  
**Base URL (Local Dev):** `http://localhost:8000/api/v1`  
**Postman Collection:** [docs/FuelRoute.postman_collection.json](../docs/FuelRoute.postman_collection.json)

---

## Endpoints

| Method | Path | Purpose | Doc |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health/` | Service and PostgreSQL health check | [health.md](health.md) |
| `POST` | `/api/v1/routes/calculate/` | Route geometry + ordered nearby corridor stations | [routes-calculate.md](routes-calculate.md) |
| `POST` | `/api/v1/routes/plan/` | **Primary endpoint:** route, optimal fuel stops, consumption & cost | [routes-plan.md](routes-plan.md) |

---

## Common Headers

```http
Content-Type: application/json
Accept: application/json
```

---

## Standard Error Format

All `4xx` / `5xx` error responses follow a uniform JSON envelope:

```json
{
  "success": false,
  "error": {
    "code": "location_outside_us",
    "message": "Location 'Toronto, ON, Canada' appears to be outside the United States."
  }
}
```

Field validation failures also include a `"details"` object with per-field errors.

### Error Codes

| HTTP Status | `error.code` | Cause |
| --- | --- | --- |
| `400` | `validation_error` | Missing/blank fields, identical `start` and `finish`, or out-of-range parameters |
| `400` | `invalid_route_request` | Normalized `start` and `finish` match or resolve to the same coordinates |
| `400` | `location_not_found` | Geocoder returned zero U.S. matches |
| `400` | `location_outside_us` | Address suffix, country metadata, or coordinates lie outside the U.S. |
| `400` | `invalid_optimization_input` | Non-positive distance, range, or MPG passed to optimizer |
| `422` | `infeasible_fuel_route` | Route exceeds `max_range_miles` and has a corridor gap `> max_range_miles` |
| `429` | `rate_limit_exceeded` | Upstream OpenRouteService rate limit (`429`) |
| `502` | `provider_error` | Upstream HTTP `4xx`/`5xx` or network failure |
| `502` | `malformed_provider_response` | Invalid JSON or missing required GeoJSON fields from upstream |
| `503` | `routing_provider_not_configured` | `ORS_API_KEY` not set on the server |
| `504` | `provider_timeout` | Upstream request exceeded `ORS_TIMEOUT_SECONDS` |
