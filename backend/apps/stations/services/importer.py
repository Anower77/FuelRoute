"""Batch importer service for cleaned FuelRoute station records."""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from apps.stations.models import (
    FuelStation,
    GeocodingCache,
    GeocodingPrecision,
    GeocodingStatus,
)
from apps.stations.services.data_cleaning import (
    CleanedStationRecord,
    CleaningReport,
    clean_station_csv,
)


@dataclass
class ImportSummary:
    csv_path: str
    cleaning_report: CleaningReport
    imported_count: int = 0
    already_existed_count: int = 0
    cache_enriched_on_import: int = 0

    def to_dict(self, include_rejected_records: bool = False) -> dict:
        return {
            'csv_path': self.csv_path,
            'imported_count': self.imported_count,
            'already_existed_count': self.already_existed_count,
            'cache_enriched_on_import': self.cache_enriched_on_import,
            'cleaning': self.cleaning_report.to_dict(
                include_records=include_rejected_records
            ),
        }


def _record_key_from_model_tuple(row: tuple) -> tuple:
    opis_id, name, address, city, state, rack_id, retail_price = row
    return (
        opis_id,
        name,
        address,
        city,
        state,
        rack_id,
        Decimal(retail_price).quantize(Decimal('0.00000001')),
    )


def import_fuel_stations_from_csv(
    csv_path: str | Path,
    batch_size: int = 1000,
) -> ImportSummary:
    """
    Clean, validate, and idempotently batch-import fuel station records.

    Query count is O(1) for pre-flight existence and geocoding-cache checks,
    plus ``ceil(new_records / batch_size)`` bulk inserts.
    """
    if batch_size <= 0:
        raise ValueError('batch_size must be a positive integer.')

    cleaned_records, cleaning_report = clean_station_csv(csv_path)
    summary = ImportSummary(
        csv_path=str(csv_path),
        cleaning_report=cleaning_report,
    )

    if not cleaned_records:
        return summary

    # Fetch existing record keys in one query so re-runs are fast and idempotent.
    existing_keys = {
        _record_key_from_model_tuple(row)
        for row in FuelStation.objects.values_list(
            'opis_id',
            'name',
            'address',
            'city',
            'state',
            'rack_id',
            'retail_price',
        )
    }

    to_create_records: list[CleanedStationRecord] = []
    for record in cleaned_records:
        if record.dedup_key() in existing_keys:
            summary.already_existed_count += 1
        else:
            to_create_records.append(record)

    if not to_create_records:
        return summary

    # Pre-populate coordinates from GeocodingCache if any addresses were already geocoded.
    address_keys = {
        GeocodingCache.build_address_key(r.address, r.city, r.state)
        for r in to_create_records
    }
    cached_by_key = {
        entry.address_key: entry
        for entry in GeocodingCache.objects.filter(
            address_key__in=address_keys,
            status=GeocodingStatus.SUCCESS,
        )
    }

    now = timezone.now()
    objects_to_insert: list[FuelStation] = []
    for record in to_create_records:
        addr_key = GeocodingCache.build_address_key(
            record.address,
            record.city,
            record.state,
        )
        cached = cached_by_key.get(addr_key)
        if cached and cached.latitude is not None and cached.longitude is not None:
            summary.cache_enriched_on_import += 1
            station = FuelStation(
                opis_id=record.opis_id,
                name=record.name,
                address=record.address,
                city=record.city,
                state=record.state,
                rack_id=record.rack_id,
                retail_price=record.retail_price,
                latitude=cached.latitude,
                longitude=cached.longitude,
                geocoding_status=GeocodingStatus.SUCCESS,
                geocoding_precision=cached.precision,
                geocoded_at=now,
            )
        else:
            station = FuelStation(
                opis_id=record.opis_id,
                name=record.name,
                address=record.address,
                city=record.city,
                state=record.state,
                rack_id=record.rack_id,
                retail_price=record.retail_price,
                geocoding_status=GeocodingStatus.PENDING,
                geocoding_precision=GeocodingPrecision.NONE,
            )
        objects_to_insert.append(station)

    with transaction.atomic():
        FuelStation.objects.bulk_create(
            objects_to_insert,
            batch_size=batch_size,
            ignore_conflicts=True,
        )

    summary.imported_count = len(objects_to_insert)
    return summary
