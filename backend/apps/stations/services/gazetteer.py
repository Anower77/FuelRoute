"""Offline U.S. city/state coordinate enrichment using authoritative gazetteer data."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.stations.models import (
    FuelStation,
    GeocodingCache,
    GeocodingPrecision,
    GeocodingStatus,
)


def _normalize_city_key(city: str) -> str:
    text = (city or '').upper().strip()
    text = re.sub(r'[^A-Z0-9 ]', ' ', text)
    return ' '.join(text.split())


def _is_valid_us_coordinate(lat: Decimal, lon: Decimal) -> bool:
    return Decimal('15.0') <= lat <= Decimal('72.0') and Decimal('-180.0') <= lon <= Decimal('-64.0')


@dataclass
class GazetteerEnrichmentSummary:
    gazetteer_path: str
    gazetteer_entries_loaded: int = 0
    pending_stations_scanned: int = 0
    stations_enriched: int = 0
    stations_unmatched: int = 0
    cache_entries_created: int = 0

    def to_dict(self) -> dict:
        return {
            'gazetteer_path': self.gazetteer_path,
            'gazetteer_entries_loaded': self.gazetteer_entries_loaded,
            'pending_stations_scanned': self.pending_stations_scanned,
            'stations_enriched': self.stations_enriched,
            'stations_unmatched': self.stations_unmatched,
            'cache_entries_created': self.cache_entries_created,
        }


def load_city_coordinates_csv(
    csv_path: str | Path,
) -> tuple[dict[tuple[str, str], tuple[Decimal, Decimal]], dict[tuple[str, str], tuple[Decimal, Decimal]]]:
    """
    Load ``(city, state) -> (latitude, longitude)`` mappings from CSV.

    Returns exact-normalized and space-collapsed lookup maps.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f'Gazetteer CSV file not found: {path}')

    exact_map: dict[tuple[str, str], tuple[Decimal, Decimal]] = {}
    compact_map: dict[tuple[str, str], tuple[Decimal, Decimal]] = {}

    with path.open('r', encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            raw_city = (row.get('city') or '').strip()
            raw_state = (row.get('state') or '').strip().upper()
            raw_lat = (row.get('latitude') or '').strip()
            raw_lon = (row.get('longitude') or '').strip()
            if not (raw_city and raw_state and raw_lat and raw_lon):
                continue

            try:
                lat = Decimal(raw_lat).quantize(Decimal('0.000001'))
                lon = Decimal(raw_lon).quantize(Decimal('0.000001'))
            except InvalidOperation:
                continue

            if not _is_valid_us_coordinate(lat, lon):
                continue

            exact_key = (raw_city.upper(), raw_state)
            norm_key = (_normalize_city_key(raw_city), raw_state)
            compact_key = (_normalize_city_key(raw_city).replace(' ', ''), raw_state)

            exact_map.setdefault(exact_key, (lat, lon))
            exact_map.setdefault(norm_key, (lat, lon))
            compact_map.setdefault(compact_key, (lat, lon))

    return exact_map, compact_map


def enrich_stations_from_gazetteer(
    csv_path: str | Path,
    batch_size: int = 1000,
    state: str | None = None,
) -> GazetteerEnrichmentSummary:
    """
    Populate coordinates for FuelStation rows missing latitude/longitude.

    Existing stations that already have valid coordinates (such as higher-precision
    address-level Nominatim coordinates) are never overwritten.
    """
    if batch_size <= 0:
        raise ValueError('batch_size must be a positive integer.')

    exact_map, compact_map = load_city_coordinates_csv(csv_path)
    summary = GazetteerEnrichmentSummary(
        gazetteer_path=str(csv_path),
        gazetteer_entries_loaded=len(compact_map),
    )

    qs = FuelStation.objects.filter(
        Q(latitude__isnull=True) | Q(longitude__isnull=True)
    )
    if state:
        qs = qs.filter(state=state.strip().upper())

    pending_stations = list(qs.order_by('id'))
    summary.pending_stations_scanned = len(pending_stations)
    if not pending_stations:
        return summary

    now = timezone.now()
    to_update: list[FuelStation] = []
    cache_candidates: dict[str, GeocodingCache] = {}

    for station in pending_stations:
        state_code = station.state.strip().upper()
        city_upper = station.city.strip().upper()
        city_norm = _normalize_city_key(station.city)

        coords = (
            exact_map.get((city_upper, state_code))
            or exact_map.get((city_norm, state_code))
            or compact_map.get((city_norm.replace(' ', ''), state_code))
        )
        if coords is None:
            summary.stations_unmatched += 1
            continue

        lat, lon = coords
        station.latitude = lat
        station.longitude = lon
        station.geocoding_status = GeocodingStatus.SUCCESS
        station.geocoding_precision = GeocodingPrecision.CITY
        station.geocoding_error = ''
        station.geocoded_at = now
        to_update.append(station)

        addr_key = GeocodingCache.build_address_key(
            station.address,
            station.city,
            state_code,
        )
        if addr_key not in cache_candidates:
            cache_candidates[addr_key] = GeocodingCache(
                address_key=addr_key,
                address=station.address,
                city=station.city,
                state=state_code,
                provider='geonames',
                status=GeocodingStatus.SUCCESS,
                precision=GeocodingPrecision.CITY,
                latitude=lat,
                longitude=lon,
                query_used=f'{station.city}, {state_code}, USA',
                attempt_count=1,
                last_error='',
                last_attempted_at=now,
            )

    if to_update:
        existing_cache_keys = set(
            GeocodingCache.objects.filter(
                address_key__in=cache_candidates.keys()
            ).values_list('address_key', flat=True)
        )
        new_cache_entries = [
            entry
            for key, entry in cache_candidates.items()
            if key not in existing_cache_keys
        ]

        with transaction.atomic():
            FuelStation.objects.bulk_update(
                to_update,
                [
                    'latitude',
                    'longitude',
                    'geocoding_status',
                    'geocoding_precision',
                    'geocoding_error',
                    'geocoded_at',
                ],
                batch_size=batch_size,
            )
            if new_cache_entries:
                GeocodingCache.objects.bulk_create(
                    new_cache_entries,
                    batch_size=batch_size,
                    ignore_conflicts=True,
                )

        summary.stations_enriched = len(to_update)
        summary.cache_entries_created = len(new_cache_entries)

    return summary
