# FuelRoute Data Directory

Reference and source datasets for U.S. fuel station pricing and coordinate enrichment:

- `fuel-prices-for-be-assessment.csv` — Cleaned CSV export of the OPIS fuel price assessment spreadsheet (`8,151` raw rows; `7,505` valid U.S. rows across 48 states after excluding 620 Canadian rows and 26 exact duplicates).
- `us_city_coordinates.csv` — Authoritative U.S. `(city, state)` centroid lookup (`3,813` entries) derived from the [GeoNames U.S. Postal Codes](https://download.geonames.org/export/zip/US.zip) dataset (CC-BY 4.0) for zero-API-call offline enrichment via `python manage.py enrich_station_coordinates`.
