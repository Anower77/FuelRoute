# FuelRoute REST API Documentation

**Production Base URL:** `https://api.fuelroute.15.206.76.196.sslip.io/api/v1`  
**Local Base URL:** `http://localhost:8000/api/v1`  
**Postman Collection:** [docs/FuelRoute.postman_collection.json](../docs/FuelRoute.postman_collection.json)

---

## API Overview & Error Mapping

```mermaid
flowchart TD
    classDef client fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef ok fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef err fill:#fef2f2,stroke:#dc2626,color:#0f172a

    Client["Client Application"]:::client --> EP1["GET /health/"]:::ok
    Client --> EP2["POST /routes/calculate/"]:::ok
    Client --> EP3["POST /routes/plan/"]:::ok

    EP1 -->|"DB Down"| E503["503 Service Unavailable"]:::err
    EP2 -->|"Invalid / Non-US"| E400["400 Bad Request"]:::err
    EP3 -->|"Invalid / Non-US"| E400
    EP3 -->|"Gap Exceeds Range"| E422["422 Unprocessable Entity"]:::err
    EP3 -->|"ORS Rate Limit"| E429["429 Too Many Requests"]:::err
    EP3 -->|"ORS Upstream Error"| E502["502 Bad Gateway"]:::err
    EP3 -->|"ORS Timeout"| E504["504 Gateway Timeout"]:::err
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
