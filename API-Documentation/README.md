# FuelRoute REST API Documentation

**Production Base URL:** `https://api.fuelroute.15.206.76.196.sslip.io/api/v1`  
**Local Base URL:** `http://localhost:8000/api/v1`  
**Postman Collection:** [docs/FuelRoute.postman_collection.json](../docs/FuelRoute.postman_collection.json)

---

## API Overview & Error Flow

```mermaid
flowchart LR
    Client["Client"] -->|GET /health/| Health["200 OK / 503 Degraded"]
    Client -->|POST /routes/calculate/| Calc["Route + Corridor Stations"]
    Client -->|POST /routes/plan/| Plan["Route + Stops + Total Fuel Cost"]

    subgraph Validation["Error Status Mapping"]
        direction TB
        V1["Invalid / Non-US Input"] --> E400["400 Bad Request"]
        V2["Corridor Gap exceeds Max Range"] --> E422["422 Unprocessable Entity"]
        V3["ORS Rate Limit"] --> E429["429 Too Many Requests"]
        V4["ORS Upstream Failure"] --> E502["502 Bad Gateway"]
        V5["Missing ORS_API_KEY / DB Down"] --> E503["503 Service Unavailable"]
        V6["ORS Request Timeout"] --> E504["504 Gateway Timeout"]
    end

    Calc -.->|On Error| Validation
    Plan -.->|On Error| Validation
```

---

## Endpoints

| Method | Path | Purpose | Spec |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health/` | API & PostgreSQL connectivity check | [health.md](health.md) |
| `POST` | `/api/v1/routes/calculate/` | Driving route + nearby corridor stations | [routes-calculate.md](routes-calculate.md) |
| `POST` | `/api/v1/routes/plan/` | **Primary:** route, optimal fuel stops, consumption & cost | [routes-plan.md](routes-plan.md) |

**Required Headers:** `Content-Type: application/json`, `Accept: application/json`

---

## Standard Error Format & Codes

```json
{
  "success": false,
  "error": {
    "code": "location_outside_us",
    "message": "Location 'Toronto, ON, Canada' appears to be outside the United States."
  }
}
```
*(Serializer validation errors also include `"details": { "<field>": [...] }`.)*

| HTTP | `error.code` | Cause |
| --- | --- | --- |
| `400` | `validation_error` / `invalid_route_request` | Blank/missing fields, identical endpoints, out-of-range bounds |
| `400` | `location_not_found` / `location_outside_us` | Zero U.S. matches or location outside U.S. bounds |
| `400` | `invalid_optimization_input` | Non-positive distance, range, or MPG |
| `422` | `infeasible_fuel_route` | Route `> max_range_miles` with corridor gap `> max_range_miles` |
| `429` | `rate_limit_exceeded` | Upstream OpenRouteService rate limit |
| `502` | `provider_error` / `malformed_provider_response` | Upstream error or invalid GeoJSON payload |
| `503` | `routing_provider_not_configured` | `ORS_API_KEY` missing on server |
| `504` | `provider_timeout` | Upstream exceeded `ORS_TIMEOUT_SECONDS` |
