# `GET /api/v1/health/`

Verifies API process health and PostgreSQL connectivity.

---

## Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant V as health_check
    participant DB as PostgreSQL

    C->>V: GET /api/v1/health/
    V->>DB: SELECT 1;
    alt Database Connected
        DB-->>V: (1,)
        V-->>C: 200 OK {status: "ok", database: "connected"}
    else DatabaseError
        DB-->>V: Error
        V-->>C: 503 Service Unavailable {status: "degraded", database: "disconnected"}
    end
```

---

## Example & Responses

```bash
curl -s https://api.fuelroute.15.206.76.196.sslip.io/api/v1/health/
```

**`200 OK`**
```json
{
  "status": "ok",
  "service": "fuelroute-backend",
  "database": "connected"
}
```

**`503 Service Unavailable`**
```json
{
  "status": "degraded",
  "service": "fuelroute-backend",
  "database": "disconnected"
}
```
