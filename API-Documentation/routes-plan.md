# `POST /api/v1/routes/plan/` (Primary Endpoint)

Calculates a U.S. driving route, finds nearby corridor stations, and computes the minimum-cost reachable refueling sequence and total fuel cost.

---

## Execution & Optimization Flow

```mermaid
flowchart TD
    classDef proc fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef dec fill:#f8fafc,stroke:#64748b,color:#0f172a
    classDef err fill:#fef2f2,stroke:#dc2626,color:#0f172a

    Req["POST /api/v1/routes/plan/"]:::proc --> Val{"Valid US Inputs?"}:::dec
    Val -->|"No"| E400["400 Bad Request"]:::err
    Val -->|"Yes"| Route["RouteCalculationService (ORS + Cache)"]:::proc

    Route -->|"Upstream Issue"| E5XX["429 / 502 / 503 / 504"]:::err
    Route -->|"Route Ready"| GIS["Corridor Station Match (SQL + Haversine)"]:::proc

    GIS --> Check{"Distance within Range?"}:::dec
    Check -->|"Yes"| Zero["200 OK: 0 Stops ($0.00)"]:::proc
    Check -->|"No"| Gap{"Gap Exceeds Range?"}:::dec

    Gap -->|"Yes"| E422["422 infeasible_fuel_route"]:::err
    Gap -->|"No"| DP["Dijkstra Partial-Refuel Solver"]:::proc
    DP --> OK["200 OK: Stops & Fuel Cost"]:::proc
```

---

## Request Schema

| Field | Type | Required | Default / Bounds |
| --- | --- | --- | --- |
| `start` | `string` | Yes | U.S. address/city (`max_length=255`) |
| `finish` | `string` | Yes | Distinct U.S. address/city |
| `corridor_miles` | `number` | No | Default `5.0` (`0.1 <= value <= 50.0`) |
| `max_range_miles` | `number` | No | Default `500.0` (`50.0 <= value <= 2000.0`) |
| `fuel_efficiency_mpg` | `number` | No | Default `10.0` (`1.0 <= value <= 150.0`) |

```bash
curl -s -X POST https://api.fuelroute.15.206.76.196.sslip.io/api/v1/routes/plan/ \
  -H "Content-Type: application/json" \
  -d '{"start": "New York, NY, USA", "finish": "Chicago, IL, USA", "corridor_miles": 5.0}'
```

---

## Success Response (`200 OK`)

```json
{
  "success": true,
  "corridor_miles": 5.0,
  "nearby_stations_count": 9,
  "map_url": "https://fuelroute.15.206.76.196.sslip.io/planner?start=New+York%2C+NY%2C+USA&finish=Chicago%2C+IL%2C+USA&corridor_miles=5.0",
  "route": {
    "start": { "address": "New York, NY, USA", "coordinates": [-74.006, 40.7128] },
    "finish": { "address": "Chicago, IL, USA", "coordinates": [-87.6298, 41.8781] },
    "distance_meters": 1277446.8,
    "distance_miles": 793.77,
    "duration_seconds": 48958.8,
    "duration_minutes": 815.98,
    "geometry": { "type": "LineString", "coordinates": [[-74.006, 40.7128], [-87.6298, 41.8781]] },
    "bbox": [-87.66, 40.71, -74.0, 41.88]
  },
  "vehicle": {
    "fuel_efficiency_mpg": 10.0,
    "max_range_miles": 500.0,
    "tank_capacity_gallons": 50.0
  },
  "fuel_summary": {
    "total_fuel_consumed_gallons": 79.377,
    "total_fuel_purchased_gallons": 29.377,
    "total_fuel_cost_usd": 97.07,
    "starting_fuel_consumed_gallons": 50.0,
    "starting_fuel_price_per_gallon": 3.079,
    "total_trip_fuel_cost_usd": 251.02,
    "stops_count": 3
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "station_id": 6,
      "opis_id": 35,
      "name": "ACI TRUCK STOP",
      "address": "US-46",
      "city": "Columbia",
      "state": "NJ",
      "coordinates": [-75.091121, 40.925225],
      "price_per_gallon": 3.079,
      "mile_marker": 69.5,
      "distance_from_route_miles": 0.18,
      "distance_from_previous_miles": 69.5,
      "gallons_purchased": 6.95,
      "cost_usd": 21.4
    }
  ],
  "assumptions": {
    "vehicle_max_range_miles": 500.0,
    "fuel_efficiency_mpg": 10.0,
    "tank_capacity_gallons": 50.0,
    "starting_fuel_state": "full_tank",
    "refueling_strategy": "optimal_partial_refueling",
    "ending_fuel_target_gallons": 0.0,
    "notes": "..."
  }
}
```
