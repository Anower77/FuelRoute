# FuelRoute Database Design & CSV Pipeline

**Engine:** PostgreSQL 16 (`postgres:16-alpine`, `psycopg` 3)  
**Migration:** `backend/apps/stations/migrations/0001_initial.py`

> **PostGIS Decision:** `postgres:16-alpine` omits PostGIS/GDAL binaries, so coordinates use indexed `DecimalField(9, 6)` columns queried with a PostgreSQL bounding-box filter + Python Haversine math.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    STATIONS_FUEL_STATION {
        bigint id PK
        int opis_id "Indexed (non-unique)"
        varchar name
        varchar address
        varchar city "Indexed"
        varchar state "Char(2), Indexed"
        int rack_id "Indexed"
        decimal retail_price "Decimal(12,8), positive"
        decimal latitude "Decimal(9,6), Nullable"
        decimal longitude "Decimal(9,6), Nullable"
        varchar geocoding_status "pending|success|failed|skipped"
        varchar geocoding_precision "none|address|city"
        text geocoding_error
        datetime geocoded_at
        datetime created_at
        datetime updated_at
    }

    STATIONS_GEOCODING_CACHE {
        bigint id PK
        varchar address_key UK "SHA-256(address|city|state|US)"
        varchar address
        varchar city "Indexed with state"
        varchar state "Char(2)"
        varchar provider "Default: nominatim"
        varchar status "pending|success|failed|skipped"
        varchar precision "none|address|city"
        decimal latitude "Decimal(9,6), Nullable"
        decimal longitude "Decimal(9,6), Nullable"
        varchar query_used
        int attempt_count
        text last_error
        datetime last_attempted_at
    }

    STATIONS_GEOCODING_CACHE ||..o{ STATIONS_FUEL_STATION : "pre-fills coords via address_key"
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
    CSV["data/fuel-prices-for-be-assessment.csv (8,151 rows, 6,738 unique OPIS IDs)"] --> Clean["clean_station_csv()"]
    Clean -->|"Rejected: 620"| NonUS["Canadian provinces (non_us_location)"]
    Clean -->|"Rejected: 26"| Dup["Exact duplicates (exact_duplicate)"]
    Clean -->|"Accepted: 7,505 (48 US states)"| Import["import_fuel_stations (batch_size=1000)"]

    Import --> CacheLookup{"address_key in GeocodingCache?"}
    CacheLookup -->|"Hit"| Prefill["Save coordinates immediately"]
    CacheLookup -->|"Miss"| Pending["Insert with status = pending"]

    Pending --> Offline["manage.py geocode_fuel_stations (min 1.1s/req)"]
    Offline -->|"1st try"| Full["Nominatim structured/full address"]
    Full -->|"Miss"| Fallback["City + State centroid fallback"]
    Full -->|"Hit"| CacheSave["Update GeocodingCache + FuelStation"]
    Fallback --> CacheSave
```

### OPIS Price Statistics
- **Min:** `2.68733333` USD/gal | **Max:** `6.399` USD/gal | **Mean:** `3.49897393` USD/gal ([full report](docs/data-quality-report.md)).
