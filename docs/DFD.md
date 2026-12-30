# FuelRoute Data Flow Diagrams (DFD)

> **Notation:** `[External Entity]` · `([Process])` · `[(Data Store)]`

---

## 1. Level 0 — Context Diagram

```mermaid
flowchart TD
    classDef entity fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef sys fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef ext fill:#fffbeb,stroke:#d97706,color:#0f172a

    User["User / React SPA"]:::entity -->|"Trip Inputs"| Sys(["0.0 FuelRoute System"]):::sys
    Sys -->|"Route, Stops & Cost"| User

    CSV["OPIS CSV (8,151 Rows)"]:::entity -->|"Raw Station Data"| Sys

    Sys -->|"US Route Request"| HeiGIT["HeiGIT Pelias & ORS"]:::ext
    HeiGIT -->|"Coords & Geometry"| Sys

    Sys -->|"Offline Address Batch"| Nom["Nominatim API"]:::ext
    Nom -->|"Lat / Lon"| Sys
```

---

## 2. Level 1 — System Processes & Data Stores

```mermaid
flowchart TD
    classDef entity fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef proc fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef store fill:#eff6ff,stroke:#2563eb,color:#0f172a
    classDef ext fill:#fffbeb,stroke:#d97706,color:#0f172a
    classDef err fill:#fef2f2,stroke:#dc2626,color:#0f172a

    subgraph Offline["Offline Data Ingestion Pipeline"]
        direction TB
        CSV["OPIS CSV"]:::entity -->|"Raw Rows"| P1(["1.0 Clean & Import"]):::proc
        P1 -->|"646 Rejected"| Rpt["Quality Report"]:::err
        P1 -->|"7,505 US Rows"| D1[("D1: stations_fuel_station")]:::store

        D1 -->|"Pending Rows"| P2(["2.0 Offline Geocoder"]):::proc
        P2 <-->|"SHA-256 Lookup"| D2[("D2: stations_geocoding_cache")]:::store
        P2 <-->|"Rate-Limited Query"| Nom["Nominatim API"]:::ext
        P2 -->|"Coords & Status"| D1
    end

    subgraph Online["Live Route Planning Pipeline"]
        direction TB
        User["User Client"]:::entity -->|"Start / Finish"| P3(["3.0 Resolve & Route"]):::proc
        P3 <-->|"Cache Lookup"| D3[("D3: Django Cache")]:::store
        P3 <-->|"Cold Request"| ORS["HeiGIT API"]:::ext

        P3 -->|"LineString"| P4(["4.0 Corridor Match"]):::proc
        D1 -->|"BBox Candidates"| P4
        P4 -->|"Ordered Stations"| P5(["5.0 Fuel Optimizer"]):::proc
        P3 -->|"Distance & MPG"| P5
        P5 -->|"Plan JSON or 422"| User
    end
```

---

## 3. Level 2 — `POST /api/v1/routes/plan/` Data Flow

```mermaid
flowchart TD
    classDef entity fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef proc fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef store fill:#eff6ff,stroke:#2563eb,color:#0f172a
    classDef err fill:#fef2f2,stroke:#dc2626,color:#0f172a

    Req["Validated Trip Request"]:::entity --> P31(["3.1 Geocode Check"]) :::proc
    P31 <-->|"SHA-256 Key"| D3[("D3: Geocode / Route Cache")]:::store
    P31 -->|"Start & Finish Coords"| P32(["3.2 Fetch Driving Route"]):::proc
    P32 -->|"GeoJSON LineString"| P41(["4.1 Padded BBox Query"]):::proc

    P41 -->|"Lat / Lon Window"| D1[("D1: stations_fuel_station")]:::store
    D1 -->|"Geocoded Rows"| P42(["4.2 Haversine Filter"]):::proc
    P42 -->|"Sorted Candidates"| P51(["5.1 Gap Feasibility Check"]):::proc

    P51 -->|"Gap Exceeds Range"| E422["HTTP 422 Infeasible"]:::err
    P51 -->|"Feasible Graph"| P52(["5.2 Dijkstra Refuel Solver"]):::proc
    P52 -->|"Optimal Stops & Cost"| Res["HTTP 200 Plan JSON"]:::entity
```

---

## 4. Data Stores & Payload Dictionary

| Store / Flow | Backing Storage | Key Fields |
| --- | --- | --- |
| **D1: `stations_fuel_station`** | PostgreSQL 16 | `opis_id`, `name`, `address`, `city`, `state`, `rack_id`, `retail_price`, `latitude`, `longitude`, `geocoding_status` |
| **D2: `stations_geocoding_cache`** | PostgreSQL 16 | `address_key`, `latitude`, `longitude`, `precision`, `status`, `attempt_count` |
| **D3: Django Cache** | PostgreSQL `DatabaseCache` (`fuelroute_api_cache`) | Geocode entries (`7d` TTL) and ORS `LineString` routes (`1h` TTL) |
| **Corridor Candidates** | In-memory dataclass | `station_id`, `coordinates`, `price_per_gallon`, `mile_marker`, `distance_from_route_miles` |
| **Plan Response** | HTTP JSON | `route`, `vehicle`, `fuel_summary`, `fuel_stops`, `assumptions` |
