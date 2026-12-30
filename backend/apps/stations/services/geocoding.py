"""
Configurable, rate-limited, cache-backed geocoding pipeline for FuelRoute.

Important operational rules:
- Never call external geocoding APIs inside normal HTTP/route API requests.
- Never invent coordinates when a provider returns no match or errors.
- Always check ``GeocodingCache`` before issuing external requests so identical
  addresses are only geocoded once.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Callable

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.stations.models import (
    FuelStation,
    GeocodingCache,
    GeocodingPrecision,
    GeocodingStatus,
)


@dataclass(frozen=True)
class GeocodeResult:
    success: bool
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    precision: str = GeocodingPrecision.NONE
    query_used: str = ''
    error: str = ''


@dataclass
class GeocodingBatchSummary:
    cache_hits_applied: int = 0
    addresses_attempted: int = 0
    addresses_succeeded: int = 0
    addresses_failed: int = 0
    stations_updated_success: int = 0
    stations_updated_failed: int = 0

    def to_dict(self) -> dict:
        return {
            'cache_hits_applied': self.cache_hits_applied,
            'addresses_attempted': self.addresses_attempted,
            'addresses_succeeded': self.addresses_succeeded,
            'addresses_failed': self.addresses_failed,
            'stations_updated_success': self.stations_updated_success,
            'stations_updated_failed': self.stations_updated_failed,
        }


class BaseGeocodingProvider:
    """Abstract geocoding provider interface."""

    provider_name = 'base'

    def geocode(self, address: str, city: str, state: str) -> GeocodeResult:
        raise NotImplementedError


class NominatimGeocodingProvider(BaseGeocodingProvider):
    """
    OpenStreetMap Nominatim provider with strict client-side rate limiting.

    Many OPIS truckstop records use highway-exit descriptors (e.g.
    ``I-44, EXIT 283 & US-69``) rather than street numbers. This provider tries
    the full address first and falls back to structured ``city + state + US``
    only when the address query yields no result, recording the precision level
    honestly.
    """

    provider_name = 'nominatim'

    def __init__(
        self,
        base_url: str | None = None,
        user_agent: str | None = None,
        rate_limit_seconds: float | None = None,
        timeout_seconds: float | None = None,
        opener: Callable | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
    ):
        self.base_url = base_url or getattr(
            settings,
            'GEOCODING_BASE_URL',
            'https://nominatim.openstreetmap.org/search',
        )
        self.user_agent = user_agent or getattr(
            settings,
            'GEOCODING_USER_AGENT',
            'FuelRoute/0.2 (contact: engineering@fuelroute.local)',
        )
        configured_rate = (
            rate_limit_seconds
            if rate_limit_seconds is not None
            else getattr(settings, 'GEOCODING_RATE_LIMIT_SECONDS', 1.1)
        )
        self.rate_limit_seconds = max(float(configured_rate), 1.0)
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else getattr(settings, 'GEOCODING_TIMEOUT_SECONDS', 10.0)
        )
        self._opener = opener or urllib.request.urlopen
        self._sleep = sleep_fn
        self._monotonic = monotonic_fn
        self._last_request_at: float | None = None

    def _respect_rate_limit(self) -> None:
        if self._last_request_at is not None:
            elapsed = self._monotonic() - self._last_request_at
            remaining = self.rate_limit_seconds - elapsed
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at = self._monotonic()

    def _request_json(self, params: dict[str, str]) -> list[dict]:
        self._respect_rate_limit()
        url = f'{self.base_url}?{urllib.parse.urlencode(params)}'
        request = urllib.request.Request(
            url,
            headers={
                'User-Agent': self.user_agent,
                'Accept': 'application/json',
            },
        )
        with self._opener(request, timeout=self.timeout_seconds) as response:
            payload = response.read().decode('utf-8')
        data = json.loads(payload)
        if not isinstance(data, list):
            raise ValueError('Unexpected geocoding response format.')
        return data

    @staticmethod
    def _parse_coordinates(hit: dict) -> tuple[Decimal, Decimal]:
        lat = Decimal(str(hit['lat'])).quantize(Decimal('0.000001'))
        lon = Decimal(str(hit['lon'])).quantize(Decimal('0.000001'))
        if not (Decimal('-90') <= lat <= Decimal('90')):
            raise ValueError(f'Out-of-range latitude: {lat}')
        if not (Decimal('-180') <= lon <= Decimal('180')):
            raise ValueError(f'Out-of-range longitude: {lon}')
        return lat, lon

    def geocode(self, address: str, city: str, state: str) -> GeocodeResult:
        full_query = f'{address}, {city}, {state}, USA'
        try:
            hits = self._request_json({
                'q': full_query,
                'format': 'jsonv2',
                'limit': '1',
                'countrycodes': 'us',
            })
            if hits:
                lat, lon = self._parse_coordinates(hits[0])
                return GeocodeResult(
                    success=True,
                    latitude=lat,
                    longitude=lon,
                    precision=GeocodingPrecision.ADDRESS,
                    query_used=full_query,
                )

            structured_label = f'city={city}, state={state}, country=United States'
            hits = self._request_json({
                'city': city,
                'state': state,
                'country': 'United States',
                'format': 'jsonv2',
                'limit': '1',
            })
            if hits:
                lat, lon = self._parse_coordinates(hits[0])
                return GeocodeResult(
                    success=True,
                    latitude=lat,
                    longitude=lon,
                    precision=GeocodingPrecision.CITY,
                    query_used=structured_label,
                )

            return GeocodeResult(
                success=False,
                query_used=structured_label,
                error=f'No geocoding match found for {address}, {city}, {state}.',
            )
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            TimeoutError,
            OSError,
            ValueError,
            KeyError,
            InvalidOperation,
            json.JSONDecodeError,
        ) as exc:
            return GeocodeResult(
                success=False,
                query_used=full_query,
                error=f'{type(exc).__name__}: {exc}',
            )


def get_geocoding_provider(provider_name: str | None = None) -> BaseGeocodingProvider:
    selected = (
        provider_name
        or getattr(settings, 'GEOCODING_PROVIDER', 'nominatim')
    ).strip().lower()

    if selected == 'nominatim':
        return NominatimGeocodingProvider()

    raise ValueError(f"Unsupported geocoding provider: '{selected}'")


class GeocodingService:
    """Orchestrates cache lookups, rate-limited API calls, and station updates."""

    def __init__(self, provider: BaseGeocodingProvider | None = None):
        self.provider = provider or get_geocoding_provider()

    def enrich_stations(
        self,
        limit: int | None = 10,
        retry_failed: bool = False,
        state: str | None = None,
    ) -> GeocodingBatchSummary:
        summary = GeocodingBatchSummary()

        target_statuses = [GeocodingStatus.PENDING]
        if retry_failed:
            target_statuses.append(GeocodingStatus.FAILED)

        base_qs = FuelStation.objects.filter(geocoding_status__in=target_statuses)
        if state:
            base_qs = base_qs.filter(state=state.strip().upper())

        # Group pending/retryable stations by normalized address key
        address_groups: dict[str, list[FuelStation]] = {}
        for station in base_qs.order_by('id'):
            key = GeocodingCache.build_address_key(
                station.address,
                station.city,
                station.state,
            )
            address_groups.setdefault(key, []).append(station)

        if not address_groups:
            return summary

        existing_cache = {
            entry.address_key: entry
            for entry in GeocodingCache.objects.filter(
                address_key__in=address_groups.keys()
            )
        }

        now = timezone.now()

        # 1. Apply cached successes first with zero external requests
        remaining_keys: list[str] = []
        for key, stations in address_groups.items():
            cached = existing_cache.get(key)
            if (
                cached is not None
                and cached.status == GeocodingStatus.SUCCESS
                and cached.latitude is not None
                and cached.longitude is not None
            ):
                updated = self._apply_success_to_stations(
                    stations,
                    cached.latitude,
                    cached.longitude,
                    cached.precision,
                    now,
                )
                summary.cache_hits_applied += 1
                summary.stations_updated_success += updated
            elif cached is not None and cached.status == GeocodingStatus.FAILED and not retry_failed:
                updated = self._apply_failure_to_stations(
                    stations,
                    cached.last_error or 'Previously failed in cache.',
                )
                summary.cache_hits_applied += 1
                summary.stations_updated_failed += updated
            else:
                remaining_keys.append(key)

        if limit is not None:
            remaining_keys = remaining_keys[:max(0, limit)]

        # 2. Geocode remaining unique addresses (respecting provider rate limit)
        for key in remaining_keys:
            stations = address_groups[key]
            sample = stations[0]
            summary.addresses_attempted += 1

            result = self.provider.geocode(
                sample.address,
                sample.city,
                sample.state,
            )
            attempt_time = timezone.now()

            with transaction.atomic():
                cached_entry = existing_cache.get(key)
                prior_attempts = cached_entry.attempt_count if cached_entry else 0

                if result.success and result.latitude is not None and result.longitude is not None:
                    GeocodingCache.objects.update_or_create(
                        address_key=key,
                        defaults={
                            'address': sample.address,
                            'city': sample.city,
                            'state': sample.state,
                            'provider': self.provider.provider_name,
                            'status': GeocodingStatus.SUCCESS,
                            'precision': result.precision,
                            'latitude': result.latitude,
                            'longitude': result.longitude,
                            'query_used': result.query_used[:512],
                            'attempt_count': prior_attempts + 1,
                            'last_error': '',
                            'last_attempted_at': attempt_time,
                        },
                    )
                    updated = self._apply_success_to_stations(
                        stations,
                        result.latitude,
                        result.longitude,
                        result.precision,
                        attempt_time,
                    )
                    summary.addresses_succeeded += 1
                    summary.stations_updated_success += updated
                else:
                    error_msg = result.error or 'Geocoding returned no coordinates.'
                    GeocodingCache.objects.update_or_create(
                        address_key=key,
                        defaults={
                            'address': sample.address,
                            'city': sample.city,
                            'state': sample.state,
                            'provider': self.provider.provider_name,
                            'status': GeocodingStatus.FAILED,
                            'precision': GeocodingPrecision.NONE,
                            'latitude': None,
                            'longitude': None,
                            'query_used': result.query_used[:512],
                            'attempt_count': prior_attempts + 1,
                            'last_error': error_msg,
                            'last_attempted_at': attempt_time,
                        },
                    )
                    updated = self._apply_failure_to_stations(stations, error_msg)
                    summary.addresses_failed += 1
                    summary.stations_updated_failed += updated

        return summary

    @staticmethod
    def _apply_success_to_stations(
        stations: list[FuelStation],
        latitude: Decimal,
        longitude: Decimal,
        precision: str,
        geocoded_at,
    ) -> int:
        ids = [s.id for s in stations]
        return FuelStation.objects.filter(id__in=ids).update(
            latitude=latitude,
            longitude=longitude,
            geocoding_status=GeocodingStatus.SUCCESS,
            geocoding_precision=precision,
            geocoding_error='',
            geocoded_at=geocoded_at,
            updated_at=timezone.now(),
        )

    @staticmethod
    def _apply_failure_to_stations(
        stations: list[FuelStation],
        error_message: str,
    ) -> int:
        ids = [s.id for s in stations]
        return FuelStation.objects.filter(id__in=ids).update(
            geocoding_status=GeocodingStatus.FAILED,
            geocoding_error=error_message,
            updated_at=timezone.now(),
        )
