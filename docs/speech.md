# FuelRoute — Loom Video Speech & Scoring Guide (5 Minutes Max)

Use this script during your screen recording. The highlighted **Scoring Points** show exactly why each part satisfies and exceeds the Spotter Backend Django Engineer rubric.

---

## Where You Earn Full Assessment Points

| Assessment Requirement | What Evaluators Check | How FuelRoute Scores Maximum Points |
| --- | --- | --- |
| **Latest stable Django** | Framework & structure | Uses **Django 6.1.4** + DRF 3.18.3 + PostgreSQL 16 in a clean 4-app modular monolith |
| **USA start & finish inputs** | Validation & rejection | Rejects blank/identical inputs, non-U.S. suffixes, and checks Pelias `boundary.country=US` + U.S. coordinates |
| **Map + cost-optimal stops** | Accuracy & algorithm | Dijkstra partial-refueling optimization over `(station, fuel)` states (beats naive greedy selection!) + full GeoJSON + live Leaflet map |
| **500-mi range & 10 MPG cost** | Math & multi-stop handling | Supports single-tank (`0` stops), multi-stop (`1–5+` stops), and raises clean `HTTP 422` when no station is reachable within 500 mi |
| **Attached fuel prices file** | Real data quality | Cleaned all `8,151` rows -> kept `7,505` valid U.S. rows (rejected `620` Canadian + `26` duplicates) and enriched **100% (`7,505/7,505`)** across 48 states |
| **Speed & <= 1–3 map API calls** | Call efficiency & caching | Max `3` calls cold (`2` geocode + `1` route), **`0` calls per station** (local SQL + Haversine), **`0` calls cached** via shared PostgreSQL `DatabaseCache` |
| **Code quality & delivery** | Production mindset | `45` mocked automated tests, Docker Compose, GitHub Actions CI/CD, Postman collection, and live HTTPS deployment |

---

## Timed Presentation Script (~4:30 Total)

### `[0:00 – 0:40]` Introduction & High-Level Design
*(Show [docs/HLD.md](HLD.md) or GitHub repo `Anower77/FuelRoute`)*

> "Hi Spotter team, I'm Anower, and this is **FuelRoute** — a U.S. fuel-cost optimization and road-trip planning API built with **Django 6.1.4**, **Django REST Framework**, and **PostgreSQL 16**, paired with a **React + Leaflet** map frontend."
>
> "Looking at the High-Level Design, I structured the backend as a **modular monolith** with four decoupled Django apps: `routing` handles HeiGIT OpenRouteService and Pelias calls, `stations` manages OPIS fuel data and corridor matching, `optimization` runs the pure-Python minimum-cost solver, and `api` orchestrates them cleanly behind `/api/v1/routes/plan/`."

- **Points Earned:** Latest stable Django, clean separation of concerns, zero business logic inside views.

---

### `[0:40 – 2:00]` Live Postman API Demo
*(Switch to Postman — `FuelRoute API v1` collection)*

> "Let's test the live production API in Postman."
>
> 1. **Click `Health Check` (`GET /api/v1/health/`):** "This confirms the API and PostgreSQL 16 database are up and connected."
> 2. **Click `Plan Optimal Fuel Route (NYC -> Chicago)` (`POST /api/v1/routes/plan/`):** "Sending `New York, NY, USA` to `Chicago, IL, USA` returns in around a second with the full GeoJSON `LineString` route (`793.77` miles), vehicle parameters (`500`-mile range, `10` MPG, `50`-gallon tank), `3` travel-ordered fuel stops with mile markers, exact gallons purchased, per-stop cost, and the total fuel expenditure (`total_fuel_cost_usd`)."
> 3. **Click Send a second time on the same request:** "Because geocode and route responses are stored in a shared PostgreSQL `DatabaseCache` across all Gunicorn workers, repeat requests make **zero** external API calls."
> 4. **Click `Dallas -> Denver` (or `Big Cabin -> Fort Smith`):** "Here is another multi-stop route (`Dallas -> Denver`, `798.43` miles, `2` stops, `$82.11`), and a short single-tank route (`Big Cabin -> Fort Smith`, `128.57` miles) that smartly returns `0` unnecessary stops because it fits within the 500-mile range."

- **Points Earned:** Fast response, exact GeoJSON + fuel stops + 10 MPG cost, multi-stop and single-tank edge cases, `<= 3` external calls (`0` cached).

---

### `[2:00 – 3:30]` Code Walkthrough (How It Scales & Stays Fast)
*(Open VS Code or GitHub tabs for these 4 files)*

> "Quickly walking through how the backend keeps external calls minimal and optimization accurate:"
>
> 1. **[backend/apps/routing/services.py](file:///home/yamin/Desktop/FuelRoute/backend/apps/routing/services.py) & [settings.py](file:///home/yamin/Desktop/FuelRoute/backend/config/settings.py):**
>    "We validate U.S.-only inputs before calling HeiGIT Pelias (`boundary.country=US`) and OpenRouteService Directions (`1` route call). Both geocode (`7d`) and route (`1h`) caches live in PostgreSQL `DatabaseCache`, so all 3 Gunicorn workers share the same cache."
> 2. **[backend/apps/stations/services/data_cleaning.py](file:///home/yamin/Desktop/FuelRoute/backend/apps/stations/services/data_cleaning.py) & [gazetteer.py](file:///home/yamin/Desktop/FuelRoute/backend/apps/stations/services/gazetteer.py):**
>    "From the `8,151`-row OPIS file, our cleaning pipeline audited and rejected `620` Canadian rows and `26` exact duplicates while preserving distinct price feeds per OPIS ID, importing `7,505` U.S. records across `48` states. All `7,505` stations are enriched offline using GeoNames + Nominatim coordinates, so live requests **never** hit external geocoding APIs per station."
> 3. **[backend/apps/stations/services/corridor_matching.py](file:///home/yamin/Desktop/FuelRoute/backend/apps/stations/services/corridor_matching.py):**
>    "Instead of scanning 7,500 rows or calling routing APIs per station, we run **1 indexed PostgreSQL bounding-box query** over `(latitude, longitude)`, then compute local tangent-plane projection and exact Haversine distance to filter within the 5-mile corridor and order stations by `mile_marker`."
> 4. **[backend/apps/optimization/services.py](file:///home/yamin/Desktop/FuelRoute/backend/apps/optimization/services.py):**
>    "Simply picking the cheapest station fails if it's unreachable or outside range. So I implemented shortest-path dynamic programming (Dijkstra over `(station_index, remaining_fuel_miles)`) supporting partial refueling: at each stop it either buys just enough fuel to reach a cheaper downstream station, fills up before an expensive stretch, or raises `HTTP 422` if a gap exceeds `500` miles."

- **Points Earned:** Algorithmic rigor, spatial database indexing, honest data engineering (`620` non-US rows filtered cleanly), zero N+1 queries or API spam.

---

### `[3:30 – 4:25]` Live Map Visualization
*(Switch to Chrome at `https://fuelroute.15.206.76.196.sslip.io/planner`)*

> "To visualize the API output on a real map, here is the React + Leaflet UI consuming the exact same `/api/v1/routes/plan/` endpoint. I'll select `Chicago, IL -> Houston, TX` from the sample routes dropdown — it renders the route polyline, summary KPIs, and interactive refueling itinerary. Clicking any stop highlights the marker and displays its fuel price, gallons bought, and mile marker."

- **Points Earned:** Proves returned route geometry and station coordinates render accurately on a real map.

---

### `[4:25 – 4:50]` Assumptions, Testing & Wrap-Up

> "Two quick engineering notes documented transparently in every response's `assumptions` block: first, the vehicle departs with a full `500`-mile (`50`-gallon) tank and buys optimal en-route fuel down to arrival; second, `distance_from_route_miles` is geodesic corridor proximity rather than exit ramp detour distance."
>
> "Finally, the repository includes **45 automated Django tests** with mocked external HTTP, a **GitHub Actions CI/CD pipeline**, and **Docker Compose** deployment. Thank you for reviewing FuelRoute!"

---

## Follow-Up Interview Q&A Prep

- **Why Dijkstra instead of Greedy?**  
  Greedy fails when a cheap station is beyond 500 miles or when filling full at a moderately cheap station avoids an ultra-expensive station later. Dijkstra over `(station_idx, remaining_fuel)` guarantees the global minimum total fuel spend while enforcing `0 <= fuel <= 500` on every leg.
- **Why PostgreSQL `DatabaseCache` instead of `LocMemCache`?**  
  In production with 3 Gunicorn workers, `LocMemCache` isolates memory per worker so repeat requests could miss cache. `DatabaseCache` shares cached routes across all workers with zero extra Redis container cost.
- **How do you guarantee at most 1–3 external API calls?**  
  A cold route makes `2` Pelias geocode calls + `1` ORS directions call (`3` total). Station coordinates are pre-enriched offline in PostgreSQL, and corridor matching runs locally in `1` SQL query + Python Haversine math.
