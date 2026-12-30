# FuelRoute Database Design & CSV Pipeline

**Engine:** PostgreSQL 16 (`postgres:16-alpine`, `psycopg` 3)  
**Migration:** `backend/apps/stations/migrations/0001_initial.py`

> **PostGIS Decision:** `postgres:16-alpine` omits PostGIS/GDAL binaries, so coordinates use indexed `DecimalField(9, 6)` columns queried with a PostgreSQL bounding-box filter + Python Haversine math.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    STATIONS_GEOCODING_CACHE ||..o{ STATIONS_FUEL_STATION : "pre-fills coords"

    STATIONS_FUEL_STATION {
        bigint id PK
        int opis_id "Indexed"
        varchar name
        varchar address
        varchar city "Indexed"
        varchar state "Char 2 Indexed"
        int rack_id "Indexed"
        decimal retail_price "Decimal 12 8"
        decimal latitude "Nullable"
        decimal longitude "Nullable"
        varchar geocoding_status "Indexed"
        varchar geocoding_precision
        text geocoding_error
        datetime geocoded_at
        datetime created_at
        datetime updated_at
    }

    STATIONS_GEOCODING_CACHE {
        bigint id PK
        varchar address_key UK "SHA-256"
        varchar address
        varchar city "Indexed"
        varchar state "Char 2"
        varchar provider
        varchar status "Indexed"
        varchar precision
        decimal latitude "Nullable"
        decimal longitude "Nullable"
        varchar query_used
        int attempt_count
        text last_error
        datetime last_attempted_at
    }
```

---

## 2. Indexes & Constraints (`stations_fuel_station`)

| Name | Type | Definition | Purpose |
| --- | --- | --- | --- |
| `uniq_fuel_station_record` | UniqueConstraint | `(opis_id, name, address, city, state, rack_id, retail_price)` | Idempotent CSV re-imports while keeping distinct feeds per `opis_id` |
| `chk_fuel_station_positive_price` | CheckConstraint | `retail_price > 0` | Enforces valid fuel pricing |
| `idx_station_coords` | B-Tree Index | `(latitude, longitude)` | Fast single-query route bounding-box pre-filter |
| `idx_station_state_price` | B-Tree Index | `(state, retail_price)` | State price lookups |
| `idx_station_city_state` | B-Tree Index | `(city, state)` | City/state lookups |
| `idx_station_opis_state` | B-Tree Index | `(opis_id, state)` | Station feed lookups |

---

## 3. CSV Cleaning & Geocoding Pipeline

```mermaid
flowchart TD
    classDef input fill:#f1f5f9,stroke:#475569,color:#0f172a
    classDef proc fill:#ecfdf5,stroke:#059669,color:#0f172a
    classDef err fill:#fef2f2,stroke:#dc2626,color:#0f172a
    classDef db fill:#eff6ff,stroke:#2563eb,color:#0f172a
    classDef ext fill:#fffbeb,stroke:#d97706,color:#0f172a

    CSV["OPIS CSV (8,151 Rows)"]:::input --> Clean["clean_station_csv()"]:::proc

    Clean -->|"620 Rows"| RejUS["Rejected: Non-US"]:::err
    Clean -->|"26 Rows"| RejDup["Rejected: Exact Duplicate"]:::err
    Clean -->|"7,505 Valid US Rows"| Imp["import_fuel_stations (Batch 1,000)"]:::proc

    Imp --> CacheCheck{"Cached Address?"}:::input
    CacheCheck -->|"Hit"| Ready["Insert with Coords"]:::db
    CacheCheck -->|"Miss"| Pend["Insert as Pending"]:::db

    Pend --> Gaz["enrich_station_coordinates (GeoNames CSV)"]:::proc
    Pend --> Batch["geocode_fuel_stations (Nominatim API)"]:::proc
    Gaz -->|"100% City Coords"| Save["Update Cache & Station"]:::db
    Batch -->|"Address Exit Coords"| Save
```

### OPIS Price Summary
- **Unique `OPIS Truckstop ID`s:** `6,738` across `48` contiguous U.S. states
- **Price Range:** Min `2.68733333` · Max `6.399` · Mean `3.49897393` USD/gal ([full report](data-quality-report.md))
