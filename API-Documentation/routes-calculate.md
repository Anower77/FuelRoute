# `POST /api/v1/routes/calculate/`

Resolves two U.S. locations, calculates the driving route via HeiGIT OpenRouteService, and returns all geocoded `FuelStation` records within the configured corridor radius, ordered by approximate mile marker along the route.

> For full fuel-stop cost optimization, use [`POST /api/v1/routes/plan/`](routes-plan.md).

---

## Request Body

| Field | Type | Required | Constraints / Default |
| --- | --- | --- | --- |
| `start` | `string` | Yes | Non-empty U.S. address/city (`max_length=255`) |
| `finish` | `string` | Yes | Non-empty U.S. address/city, distinct from `start` |
| `corridor_miles` | `number` | No | `0.1 <= value <= MAX_CORRIDOR_MILES` (`50.0`), default `5.0` |

### Example Request

```bash
curl -s -X POST https://api.fuelroute.15.206.76.196.sslip.io/api/v1/routes/calculate/ \
  -H "Content-Type: application/json" \
  -d '{
    "start": "Big Cabin, OK",
    "finish": "Fort Smith, AR",
    "corridor_miles": 5.0
  }'
```

---

## Success Response (`200 OK`)

```json
{
  "success": true,
  "corridor_miles": 5.0,
  "station_count": 2,
  "route": {
    "start": {
      "address": "Big Cabin, OK",
      "coordinates": [-95.22348, 36.537666]
    },
    "finish": {
      "address": "Fort Smith, AR",
      "coordinates": [-94.386, 35.372017]
    },
    "distance_meters": 206910.4,
    "distance_miles": 128.57,
    "duration_seconds": 8815.9,
    "duration_minutes": 146.93,
    "geometry": {
      "type": "LineString",
      "coordinates": [[-95.223211, 36.537558], [-94.386, 35.372017]]
    },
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

### Field Notes

- All `coordinates` arrays use GeoJSON `[longitude, latitude]` order.
- `distance_from_route_miles` is geodesic straight-line distance from the route polyline, not road detour distance.
