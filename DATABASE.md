# FuelRoute Database Design & Data Pipeline

**Engine:** PostgreSQL 16 (`postgres:16-alpine`) via `psycopg` 3  
**Migration:** `backend/apps/stations/migrations/0001_initial.py`

> **PostGIS Decision:** `postgres:16-alpine` and the runtime environment do not include PostGIS or GDAL/GEOS libraries. Coordinates are stored as indexed `DecimalField(9, 6)` columns, keeping the schema zero-dependency and easy to migrate to `PointField` if PostGIS is added later.

---

## 1. Tables & Schema

### 1.1 `stations_fuel_station` (`FuelStation`)

| Column | Type | Nullable | Indexed | Notes |
| --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | No | PK | Auto-increment primary key |
| `opis_id` | `PositiveIntegerField` | No | Yes | Original OPIS Truckstop ID (not unique; repeats across price feeds) |
| `name` | `CharField(255)` | No | No | Normalized station name |
| `address` | `CharField(255)` | No | No | Highway exit or street descriptor |
| `city` | `CharField(100)` | No | Yes | Normalized city name |
| `state` | `CharField(2)` | No | Yes | Uppercase 2-letter U.S. state / DC code |
| `rack_id` | `PositiveIntegerField` | No | Yes | Wholesale rack identifier |
| `retail_price` | `DecimalField(12, 8)` | No | No | Preserves all 8 fractional OPIS digits |
| `latitude` | `DecimalField(9, 6)` | Yes | Composite | WGS84 latitude (`[-90, 90]`) |
| `longitude` | `DecimalField(9, 6)` | Yes | Composite | WGS84 longitude (`[-180, 180]`) |
| `geocoding_status` | `CharField(16)` | No | Yes | `pending`, `success`, `failed`, or `skipped` |
| `geocoding_precision` | `CharField(16)` | No | No | `''`, `address`, or `city` |
| `geocoding_error` | `TextField` | No | No | Error detail for failed geocoding attempts |
| `geocoded_at` | `DateTimeField` | Yes | No | Timestamp of coordinate resolution |
| `created_at` | `DateTimeField` | No | No | Creation timestamp |
| `updated_at` | `DateTimeField` | No | No | Update timestamp |

**Indexes:**
- `idx_station_state_price`: `(state, retail_price)`
- `idx_station_city_state`: `(city, state)`
- `idx_station_coords`: `(latitude, longitude)` — used by `find_stations_along_route` for bounding-box pre-filtering (`1` query per route request)
- `idx_station_opis_state`: `(opis_id, state)`

**Constraints:**
- `uniq_fuel_station_record`: `UniqueConstraint` on `(opis_id, name, address, city, state, rack_id, retail_price)` for idempotent re-imports without collapsing distinct prices or names sharing an `opis_id`.
- `chk_fuel_station_positive_price`: `CheckConstraint` ensuring `retail_price > 0`.

### 1.2 `stations_geocoding_cache` (`GeocodingCache`)

| Column | Type | Nullable | Indexed | Notes |
| --- | --- | --- | --- | --- |
| `id` | `BigAutoField` | No | PK | Primary key |
| `address_key` | `CharField(64)` | No | Unique | SHA-256 of normalized `address\|city\|state\|US` |
| `address`, `city`, `state` | `CharField` | No | Composite | `idx_geocache_state_city` on `(state, city)` |
| `provider` | `CharField(50)` | No | No | Default `nominatim` |
| `status` | `CharField(16)` | No | Yes | `pending`, `success`, `failed`, `skipped` |
| `precision` | `CharField(16)` | No | No | `''`, `address`, or `city` |
| `latitude`, `longitude` | `DecimalField(9, 6)` | Yes | No | Cached coordinates |
| `query_used` | `CharField(512)` | No | No | Provider query string |
| `attempt_count` | `PositiveIntegerField` | No | No | Retry counter |
| `last_error`, `last_attempted_at` | `TextField` / `DateTimeField` | Yes | No | Diagnostics for `--retry-failed` |

---

## 2. OPIS CSV Quality & Import Summary

From [docs/data-quality-report.md](docs/data-quality-report.md) (`data/fuel-prices-for-be-assessment.csv`):
- **Total CSV rows:** `8,151` (`6,738` unique `OPIS Truckstop ID`s, `57` state/province codes)
- **Imported U.S. records:** `7,505` across `48` contiguous U.S. states (`batch_size=1000`, idempotent re-run creates `0` duplicates)
- **Rejected/excluded records (`646`):** `620` Canadian province rows (`non_us_location`) + `26` exact duplicates (`exact_duplicate`)
- **Price statistics:** Min `2.68733333`, Max `6.399`, Avg `3.49897393` USD/gal
