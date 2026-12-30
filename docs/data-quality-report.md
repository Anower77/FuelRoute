# FuelRoute CSV Data Quality Report

**Source file:** `data/fuel-prices-for-be-assessment.csv` (preserved unmodified)

---

## 1. High-Level Summary

| Metric | Value |
| --- | ---: |
| Total CSV records | 8151 |
| Unique exact raw rows | 8125 |
| Exact duplicate records (extra occurrences) | 26 |
| Unique `OPIS Truckstop ID` values | 6738 |
| Invalid `OPIS Truckstop ID` values | 0 |
| Invalid fuel prices (`<= 0`, non-numeric, or `> 25.00`) | 0 |
| Unique states & provinces | 57 |
| U.S. records (48 contiguous states) | 7531 |
| Canadian records (9 provinces/territories) | 620 |

---

## 2. Missing Values (After Whitespace Trimming)

| Column | Missing / Blank Count |
| --- | ---: |
| `OPIS Truckstop ID` | 0 |
| `Truckstop Name` | 0 |
| `Address` | 0 |
| `City` | 0 |
| `State` | 0 |
| `Rack ID` | 0 |
| `Retail Price` | 0 |

> **Note:** Although no fields are blank, raw `City`, `Address`, and `Truckstop Name` values frequently contain trailing or redundant internal whitespace (e.g., `"New Castle                              "`), which the cleaning pipeline normalizes.

---

## 3. Fuel Price Statistics (All Raw Records)

| Statistic | Retail Price (USD/gal) |
| --- | ---: |
| Minimum | `2.68733333` |
| Maximum | `6.39900000` |
| Average | `3.498974` |
| Invalid / extreme prices | `0` |

---

## 4. States & Provinces Distribution

- **U.S. States (48):** AL, AR, AZ, CA, CO, CT, DE, FL, GA, IA, ID, IL, IN, KS, KY, LA, MA, MD, ME, MI, MN, MO, MS, MT, NC, ND, NE, NH, NJ, NM, NV, NY, OH, OK, OR, PA, RI, SC, SD, TN, TX, UT, VA, VT, WA, WI, WV, WY
- **Canadian Provinces/Territories (9):** AB, BC, MB, NB, NS, ON, QC, SK, YT
- **Unrecognized State Codes (0):** None

<details>
<summary>Record counts by state/province code</summary>

AB: 180 | AL: 170 | AR: 125 | AZ: 163 | BC: 121 | CA: 16 | CO: 103 | CT: 27 | DE: 18 | FL: 220 | GA: 311 | IA: 233 | ID: 65 | IL: 774 | IN: 238 | KS: 132 | KY: 122 | LA: 196 | MA: 44 | MB: 42 | MD: 64 | ME: 30 | MI: 327 | MN: 175 | MO: 250 | MS: 141 | MT: 44 | NB: 4 | NC: 195 | ND: 59 | NE: 111 | NH: 23 | NJ: 112 | NM: 107 | NS: 6 | NV: 71 | NY: 158 | OH: 263 | OK: 182 | ON: 217 | OR: 29 | PA: 217 | QC: 6 | RI: 2 | SC: 182 | SD: 62 | SK: 36 | TN: 162 | TX: 790 | UT: 98 | VA: 205 | VT: 16 | WA: 97 | WI: 297 | WV: 39 | WY: 66 | YT: 8

</details>

---

## 5. Repeated Station IDs & Conflict Analysis

| Category | Count |
| --- | ---: |
| `OPIS Truckstop ID` values appearing > 1 time (raw CSV) | 678 |
| Identical normalized rows (exact duplicate OPIS groups) | 1 |
| Price difference only (multiple retail price quotes for same station) | 451 |
| Name difference only (minor DBA/pluralization variation, e.g. `PILOT TRAVEL CENTER #1243` vs `PILOT #1243`) | 80 |
| Both name & price differences | 146 |
| Location or Rack ID conflicts (`Address` / `City` / `State` / `Rack ID` mismatch) | 0 |

> **Key finding:** Repeated `OPIS Truckstop ID` entries represent distinct retail price observations and/or minor naming variants for the same physical truckstop (`location_or_rack_conflict = 0`), not separate stations—and because `OPIS Truckstop ID` is not unique in the source data, it is indexed rather than constrained `UNIQUE` in PostgreSQL.

---

## 6. Cleaning Pipeline Outcome (U.S. Dataset)

| Outcome | Count |
| --- | ---: |
| Total CSV rows evaluated | 8151 |
| Accepted U.S. records | 7505 |
| Rejected / excluded records | 646 |
| — Excluded Canadian locations (`non_us_location`) | 620 |
| — Exact duplicates removed (`exact_duplicate`) | 26 |
| — Invalid identifiers / prices / missing / invalid state | 0 |
| Repeated OPIS IDs retained in U.S. dataset | 567 |
