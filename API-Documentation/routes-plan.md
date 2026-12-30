# `POST /api/v1/routes/plan/` (Primary Endpoint)

Calculates a U.S. driving route, matches nearby geocoded fuel stations inside the route corridor, and computes the minimum-cost feasible sequence of refueling stops and total fuel expenditure.

---

## Request Body

| Field | Type | Required | Constraints / Default |
| --- | --- | --- | --- |
| `start` | `string` | Yes | Non-empty U.S. address/city (`max_length=255`) |
| `finish` | `string` | Yes | Non-empty U.S. address/city, distinct from `start` |
| `corridor_miles` | `number` | No | `0.1 <= value <= MAX_CORRIDOR_MILES` (`50.0`), default `5.0` |
| `max_range_miles` | `number` | No | `50.0 <= value <= 2000.0`, default `500.0` |
| `fuel_efficiency_mpg` | `number` | No | `1.0 <= value <= 150.0`, default `10.0` |

### Example Request

```bash
curl -s -X POST https://api.fuelroute.15.206.76.196.sslip.io/api/v1/routes/plan/ \
  -H "Content-Type: application/json" \
  -d '{
    "start": "New York, NY, USA",
    "finish": "Chicago, IL, USA",
    "corridor_miles": 5.0
  }'
```

---

## Success Response (`200 OK`)

```json
{
  "success": true,
  "corridor_miles": 5.0,
  "nearby_stations_count": 9,
  "route": {
    "start": {
      "address": "New York, NY, USA",
      "coordinates": [-74.006, 40.7128]
    },
    "finish": {
      "address": "Chicago, IL, USA",
      "coordinates": [-87.6298, 41.8781]
    },
    "distance_meters": 1277446.8,
    "distance_miles": 793.77,
    "duration_seconds": 48958.8,
    "duration_minutes": 815.98,
    "geometry": {
      "type": "LineString",
      "coordinates": [[-74.006, 40.7128], [-87.6298, 41.8781]]
    },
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
    "notes": "Vehicle starts with a full tank (500-mile / 50-gallon range)..."
  }
}
```

---

## Response Behavior by Trip Length & Feasibility

| Scenario | HTTP Status | Behavior |
| --- | --- | --- |
| Route `<= max_range_miles` (`<= 500` mi) | `200 OK` | `stops_count: 0`, `fuel_stops: []`, `total_fuel_cost_usd: 0.0`, `total_fuel_consumed_gallons = distance / mpg` |
| Route `> max_range_miles` with reachable stations | `200 OK` | Optimal travel-ordered `fuel_stops` using partial refueling |
| Route `> max_range_miles` with a gap `> 500` mi | `422 Unprocessable Entity` | `error.code: "infeasible_fuel_route"` explaining exact unreachable gap |
