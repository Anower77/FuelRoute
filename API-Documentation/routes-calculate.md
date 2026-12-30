# `POST /api/v1/routes/calculate/`

Resolves two U.S. locations, retrieves the driving route, and returns geocoded `FuelStation` records inside the route corridor ordered by mile marker.  
*(For cost optimization, see [`POST /api/v1/routes/plan/`](routes-plan.md).)*

---

## Execution Flow

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant API as RouteCalculateWithStationsView
    participant R as RouteCalculationService (ORS + Cache)
    participant GIS as find_stations_along_route
    participant DB as PostgreSQL

    C->>API: POST /api/v1/routes/calculate/ {start, finish, corridor_miles}
    API->>R: Geocode + Directions (reuses cache)
    R-->>API: LineString geometry, distance_miles, duration_minutes, bbox
    API->>GIS: Match stations within corridor_miles
    GIS->>DB: 1 BBox SQL query on (latitude, longitude)
    DB-->>GIS: Candidate stations
    GIS-->>API: Stations filtered by geodesic dist & sorted by mile_marker
    API-->>C: 200 OK {route, station_count, stations}
```

---

## Request Schema

| Field | Type | Required | Default / Bounds |
| --- | --- | --- | --- |
| `start` | `string` | Yes | U.S. address/city (`max_length=255`) |
| `finish` | `string` | Yes | Distinct U.S. address/city |
| `corridor_miles` | `number` | No | Default `5.0` (`0.1 <= value <= 50.0`) |

```bash
curl -s -X POST https://api.fuelroute.15.206.76.196.sslip.io/api/v1/routes/calculate/ \
  -H "Content-Type: application/json" \
  -d '{"start": "Big Cabin, OK", "finish": "Fort Smith, AR", "corridor_miles": 5.0}'
```

---

## Success Response (`200 OK`)

```json
{
  "success": true,
  "corridor_miles": 5.0,
  "station_count": 2,
  "route": {
    "start": { "address": "Big Cabin, OK", "coordinates": [-95.22348, 36.537666] },
    "finish": { "address": "Fort Smith, AR", "coordinates": [-94.386, 35.372017] },
    "distance_meters": 206910.4,
    "distance_miles": 128.57,
    "duration_seconds": 8815.9,
    "duration_minutes": 146.93,
    "geometry": { "type": "LineString", "coordinates": [[-95.223211, 36.537558], [-94.386, 35.372017]] },
    "bbox": [-95.403033, 35.388061, -94.426474, 36.538887]
  },
  "stations": [
    {
      "id": 1,
      "opis_id": 7,
      "name": "WOODSHED OF BIG CABIN",
      "address": "I-44, EXIT 283 & US-69",
      "city": "Big Cabin",
      "state": "OK",
      "retail_price": 3.0073,
      "coordinates": [-95.221358, 36.537865],
      "distance_from_route_miles": 0.12,
      "mile_marker": 0.12
    }
  ]
}
```

- Coordinates use `[longitude, latitude]` order.
- `distance_from_route_miles` is geodesic straight-line distance from the polyline, not road exit detour distance.
