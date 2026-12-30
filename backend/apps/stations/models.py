"""Database models for U.S. fuel stations and geocoding cache."""

import hashlib
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from .constants import (
    MAX_VALID_FUEL_PRICE,
    MIN_VALID_FUEL_PRICE,
    US_STATE_CODES,
)


class GeocodingStatus(models.TextChoices):
    PENDING = 'pending', 'Pending'
    SUCCESS = 'success', 'Success'
    FAILED = 'failed', 'Failed'
    SKIPPED = 'skipped', 'Skipped'


class GeocodingPrecision(models.TextChoices):
    NONE = '', 'Unspecified'
    ADDRESS = 'address', 'Address / Highway Exit'
    CITY = 'city', 'City Centroid Fallback'


class FuelStation(models.Model):
    """
    Represents a cleaned U.S. fuel station pricing record from OPIS source data.

    Note: ``opis_id`` is indexed but intentionally not unique because the source
    CSV contains multiple price feeds and occasional name variations per OPIS
    truckstop identifier. Uniqueness is instead enforced across the normalized
    record signature so re-imports are idempotent without collapsing distinct
    records.
    """

    opis_id = models.PositiveIntegerField(db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=2, db_index=True)
    rack_id = models.PositiveIntegerField(db_index=True)
    retail_price = models.DecimalField(max_digits=12, decimal_places=8)

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    geocoding_status = models.CharField(
        max_length=16,
        choices=GeocodingStatus.choices,
        default=GeocodingStatus.PENDING,
        db_index=True,
    )
    geocoding_precision = models.CharField(
        max_length=16,
        choices=GeocodingPrecision.choices,
        blank=True,
        default=GeocodingPrecision.NONE,
    )
    geocoding_error = models.TextField(blank=True, default='')
    geocoded_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'stations_fuel_station'
        ordering = ['state', 'city', 'opis_id', 'retail_price']
        indexes = [
            models.Index(fields=['state', 'retail_price'], name='idx_station_state_price'),
            models.Index(fields=['city', 'state'], name='idx_station_city_state'),
            models.Index(fields=['latitude', 'longitude'], name='idx_station_coords'),
            models.Index(fields=['opis_id', 'state'], name='idx_station_opis_state'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    'opis_id',
                    'name',
                    'address',
                    'city',
                    'state',
                    'rack_id',
                    'retail_price',
                ],
                name='uniq_fuel_station_record',
            ),
            models.CheckConstraint(
                condition=Q(retail_price__gt=Decimal('0')),
                name='chk_fuel_station_positive_price',
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}

        if self.opis_id is None or self.opis_id <= 0:
            errors['opis_id'] = 'OPIS Truckstop ID must be a positive integer.'

        if self.rack_id is None or self.rack_id <= 0:
            errors['rack_id'] = 'Rack ID must be a positive integer.'

        if self.state:
            normalized_state = self.state.strip().upper()
            if normalized_state not in US_STATE_CODES:
                errors['state'] = f"'{self.state}' is not a valid U.S. state code."
        else:
            errors['state'] = 'State code is required.'

        if self.retail_price is None:
            errors['retail_price'] = 'Retail price is required.'
        elif (
            self.retail_price < MIN_VALID_FUEL_PRICE
            or self.retail_price > MAX_VALID_FUEL_PRICE
        ):
            errors['retail_price'] = (
                f'Retail price must be between {MIN_VALID_FUEL_PRICE} and '
                f'{MAX_VALID_FUEL_PRICE}.'
            )

        if (self.latitude is None) != (self.longitude is None):
            errors['latitude'] = 'Latitude and longitude must both be set or both be null.'
        elif self.latitude is not None and self.longitude is not None:
            if not (Decimal('-90') <= self.latitude <= Decimal('90')):
                errors['latitude'] = 'Latitude must be between -90 and 90.'
            if not (Decimal('-180') <= self.longitude <= Decimal('180')):
                errors['longitude'] = 'Longitude must be between -180 and 180.'

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f'{self.name} (OPIS {self.opis_id}) - {self.city}, {self.state} (${self.retail_price:.3f})'


class GeocodingCache(models.Model):
    """
    Persistent cache for normalized station addresses so identical locations are
    never requested repeatedly from external geocoding providers.
    """

    address_key = models.CharField(max_length=64, unique=True)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)

    provider = models.CharField(max_length=50, default='nominatim')
    status = models.CharField(
        max_length=16,
        choices=GeocodingStatus.choices,
        default=GeocodingStatus.PENDING,
        db_index=True,
    )
    precision = models.CharField(
        max_length=16,
        choices=GeocodingPrecision.choices,
        blank=True,
        default=GeocodingPrecision.NONE,
    )
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    query_used = models.CharField(max_length=512, blank=True, default='')
    attempt_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True, default='')
    last_attempted_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'stations_geocoding_cache'
        indexes = [
            models.Index(fields=['state', 'city'], name='idx_geocache_state_city'),
        ]

    @staticmethod
    def build_address_key(address: str, city: str, state: str) -> str:
        normalized = '|'.join([
            ' '.join((address or '').strip().upper().split()),
            ' '.join((city or '').strip().upper().split()),
            (state or '').strip().upper(),
            'US',
        ])
        return hashlib.sha256(normalized.encode('utf-8')).hexdigest()

    def __str__(self):
        return f'{self.address}, {self.city}, {self.state} [{self.status}]'
