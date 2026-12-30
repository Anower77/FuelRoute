# FuelRoute Data Flow Diagrams (DFD)

> **DFD Notation:** `[External Entity]` · `([Process])` · `[(Data Store)]` · `-- Data Payload -->`

---

## 1. Level 0 — Context Diagram

Shows all external actors/APIs interacting with the FuelRoute system boundary.

```mermaid
flowchart LR
    User["User / React SPA"] -->|"start, finish, corridor_miles, range, mpg"| System(["0.0 FuelRoute System"])
    System -->|"Route GeoJSON, Fuel Stops, Fuel Cost JSON"| User

    CSV["OPIS Station CSV (8,151 rows)"] -->|"Raw truckstop prices & addresses"| System
    System -->|"US geocode & driving route request"| HeiGIT["HeiGIT Pelias & OpenRouteService"]
    HeiGIT -->|"US coords, LineString geometry, distance, duration"| System

    System -->|"Rate-limited offline station address"| Nominatim["Nominatim Geocoding API"]
    Nominatim -->|"Station latitude, longitude"| System
```

---

## 2. Level 1 — System Process & Data Store Breakdown

Shows how CSV ingestion, offline station geocoding, live route resolution, corridor matching, and fuel optimization exchange data through FuelRoute's data stores.

```mermaid
flowchart TD
    CSV["OPIS Station CSV"] -->|"Raw rows"| P1(["1.0 Clean & Import Stations"])
    P1 -->|"646 rejected records (log/report)"| Report["Data Quality Report"]
    P1 -->|"7,505 US FuelStation records"| D1[("D1: PostgreSQL stations_fuel_station")]

    D1 -->|"Pending station addresses"| P2(["2.0 Offline Station Geocoder"])
    P2 <-->|"Address SHA-256 lookup / store"| D2[("D2: PostgreSQL stations_geocoding_cache")]
    P2 <-->|"Address query / lat-lon (min 1.1s delay)"| Nom["Nominatim API"]
    P2 -->|"Updated coordinates & status"| D1

    User["User / Client"] -->|"POST /api/v1/routes/plan/ payload"| P3(["3.0 Resolve Locations & Route"])
    P3 <-->|"Geocode (7d) & Route (1h) cache lookup"| D3[("D3: Django Cache")]
    P3 <-->|"Cold geocode & directions calls"| ORS["HeiGIT Pelias & ORS API"]

    P3 -->|"Route LineString & distance_miles"| P4(["4.0 Match Corridor Stations"])
    D1 -->|"Indexed bbox FuelStation rows (status = success)"| P4
    P4 -->|"Ordered MatchedFuelStation list (mile_marker, price)"| P5(["5.0 Optimize Fuel Stops"])
    P3 -->|"total_distance_miles & vehicle config"| P5
    P5 -->|"200 OK JSON (route, fuel_stops, fuel_summary) or 422 error"| User
```

---

## 3. Level 2 — `POST /api/v1/routes/plan/` Pipeline Data Flow

Details the internal data transformations executed during a single route-planning request.

```mermaid
flowchart LR
    Req["Validated Request (start, finish, corridor, range, mpg)"] --> P31(["3.1 Geocode Check & Validation"])
    P31 <-->|"SHA-256 address key"| D3[("D3: Geocode / Route Cache")]
    P31 -->|"Start & finish [lon, lat]"| P32(["3.2 Route Calculation"])
    P32 -->|"NormalizedRoute (GeoJSON LineString, miles, mins)"| P41(["4.1 Padded BBox Query"])

    P41 -->|"lat/lon bounds"| D1[("D1: stations_fuel_station")]
    D1 -->|"Geocoded candidates in bbox"| P42(["4.2 Tangent-Plane & Haversine Filter"])
    P42 -->|"Stations within corridor sorted by mile_marker"| P51(["5.1 Gap & Co-located Filter"])

    P51 -->|"Feasible? Gap exceeds range -> HTTP 422"| Err422["422 infeasible_fuel_route"]
    P51 -->|"Valid stops graph"| P52(["5.2 Dijkstra Partial-Refuel Solver"])
    P52 -->|"Optimal stops, gallons_purchased, cost_usd"| Res["200 OK Plan Response"]
```

---

## 4. Data Stores & Key Payloads

| Store / Flow | Backing Storage | Payload Summary |
| --- | --- | --- |
| **D1: `stations_fuel_station`** | PostgreSQL 16 | `opis_id`, `name`, `address`, `city`, `state`, `rack_id`, `retail_price`, `latitude`, `longitude`, `geocoding_status` |
| **D2: `stations_geocoding_cache`** | PostgreSQL 16 | `address_key` (SHA-256), `latitude`, `longitude`, `precision`, `status`, `attempt_count` |
| **D3: Django Cache** | `LocMemCache` (configurable) | Geocode entries (`7d` TTL) and normalized ORS `LineString` routes (`1h` TTL) |
| **Station Candidate Flow** | In-memory dataclass | `station_id`, `coordinates [lon, lat]`, `price_per_gallon`, `mile_marker`, `distance_from_route_miles` |
| **Optimized Plan Flow** | JSON response | `route`, `vehicle`, `fuel_summary`, `fuel_stops[]` (`gallons_purchased`, `cost_usd`), `assumptions` |
