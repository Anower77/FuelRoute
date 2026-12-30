"""
Business orchestration for U.S. route calculation and cache management.

Keeps external provider communication decoupled from Django REST views and
minimizes external API calls through independent geocoding and route caches.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache as default_cache

from apps.routing.exceptions import (
    LocationOutsideUSError,
    RoutingValidationError,
)
from apps.routing.providers.base import (
    BaseRoutingProvider,
    GeocodedLocation,
    NormalizedRoute,
)
from apps.routing.providers.openrouteservice import OpenRouteServiceProvider

logger = logging.getLogger(__name__)


def _normalize_address_text(address: str) -> str:
    return ' '.join((address or '').strip().split())


_NON_US_SUFFIX_RE = re.compile(
    r'(?:^|[,\s])(canada|mexico|united kingdom|uk|england|scotland|wales|'
    r'ireland|france|germany|spain|italy|australia|japan|china|india|brazil)\s*$',
    re.IGNORECASE,
)


@dataclass
class ExternalCallMetrics:
    geocode_api_calls: int = 0
    geocode_cache_hits: int = 0
    directions_api_calls: int = 0
    route_cache_hits: int = 0

    @property
    def total_external_calls(self) -> int:
        return self.geocode_api_calls + self.directions_api_calls


@dataclass(frozen=True)
class RouteCalculationResult:
    route: NormalizedRoute
    metrics: ExternalCallMetrics


class RouteCalculationService:
    """Resolves U.S. origin/destination and computes cached driving routes."""

    def __init__(
        self,
        provider: BaseRoutingProvider | None = None,
        cache_backend=None,
        geocode_cache_ttl: int | None = None,
        route_cache_ttl: int | None = None,
    ):
        self.provider = provider or OpenRouteServiceProvider()
        self.cache = cache_backend if cache_backend is not None else default_cache
        self.geocode_cache_ttl = int(
            geocode_cache_ttl
            if geocode_cache_ttl is not None
            else getattr(settings, 'ROUTING_GEOCODE_CACHE_TTL', 604800)
        )
        self.route_cache_ttl = int(
            route_cache_ttl
            if route_cache_ttl is not None
            else getattr(settings, 'ROUTING_ROUTE_CACHE_TTL', 3600)
        )

    @staticmethod
    def _geocode_cache_key(address: str) -> str:
        digest = hashlib.sha256(address.lower().encode('utf-8')).hexdigest()
        return f'routing:geocode:v1:{digest}'

    def _route_cache_key(
        self,
        start: GeocodedLocation,
        finish: GeocodedLocation,
    ) -> str:
        profile = getattr(self.provider, 'profile', 'driving-car')
        s_lon, s_lat = start.coordinates
        f_lon, f_lat = finish.coordinates
        return (
            f'routing:route:v1:{self.provider.provider_name}:{profile}:'
            f'{s_lon:.5f},{s_lat:.5f}:{f_lon:.5f},{f_lat:.5f}'
        )

    def _resolve_location(
        self,
        raw_address: str,
        metrics: ExternalCallMetrics,
    ) -> GeocodedLocation:
        cleaned = _normalize_address_text(raw_address)
        if _NON_US_SUFFIX_RE.search(cleaned):
            raise LocationOutsideUSError(
                f"Location '{cleaned}' appears to be outside the United States."
            )
        cache_key = self._geocode_cache_key(cleaned)
        cached = self.cache.get(cache_key)

        if isinstance(cached, dict) and 'coordinates' in cached:
            metrics.geocode_cache_hits += 1
            coords = cached['coordinates']
            return GeocodedLocation(
                address=cleaned,
                coordinates=(float(coords[0]), float(coords[1])),
                label=str(cached.get('label') or cleaned),
                country_code=str(cached.get('country_code') or 'US'),
            )

        location = self.provider.geocode_address(cleaned)
        metrics.geocode_api_calls += 1
        self.cache.set(
            cache_key,
            {
                'coordinates': [location.coordinates[0], location.coordinates[1]],
                'label': location.label,
                'country_code': location.country_code,
            },
            timeout=self.geocode_cache_ttl,
        )
        return location

    def calculate(
        self,
        start_address: str,
        finish_address: str,
    ) -> RouteCalculationResult:
        start_clean = _normalize_address_text(start_address)
        finish_clean = _normalize_address_text(finish_address)

        if not start_clean or not finish_clean:
            raise RoutingValidationError(
                'Both start and finish locations are required.'
            )

        if start_clean.lower() == finish_clean.lower():
            raise RoutingValidationError(
                'Start and destination locations must be different.'
            )

        metrics = ExternalCallMetrics()
        start_loc = self._resolve_location(start_clean, metrics)
        finish_loc = self._resolve_location(finish_clean, metrics)

        if (
            abs(start_loc.coordinates[0] - finish_loc.coordinates[0]) < 1e-5
            and abs(start_loc.coordinates[1] - finish_loc.coordinates[1]) < 1e-5
        ):
            raise RoutingValidationError(
                'Start and destination resolved to the same coordinates.'
            )

        route_key = self._route_cache_key(start_loc, finish_loc)
        cached_route = self.cache.get(route_key)
        if isinstance(cached_route, dict):
            metrics.route_cache_hits += 1
            route = NormalizedRoute(
                start=start_loc,
                finish=finish_loc,
                distance_meters=cached_route['distance_meters'],
                distance_miles=cached_route['distance_miles'],
                duration_seconds=cached_route['duration_seconds'],
                duration_minutes=cached_route['duration_minutes'],
                geometry=cached_route['geometry'],
                bbox=cached_route['bbox'],
            )
        else:
            route = self.provider.calculate_route(start_loc, finish_loc)
            metrics.directions_api_calls += 1
            self.cache.set(
                route_key,
                {
                    'distance_meters': route.distance_meters,
                    'distance_miles': route.distance_miles,
                    'duration_seconds': route.duration_seconds,
                    'duration_minutes': route.duration_minutes,
                    'geometry': route.geometry,
                    'bbox': route.bbox,
                },
                timeout=self.route_cache_ttl,
            )

        logger.info(
            'Route calculated (%s -> %s): geocode_calls=%d, geocode_hits=%d, '
            'directions_calls=%d, route_hits=%d, total_external_calls=%d',
            start_clean,
            finish_clean,
            metrics.geocode_api_calls,
            metrics.geocode_cache_hits,
            metrics.directions_api_calls,
            metrics.route_cache_hits,
            metrics.total_external_calls,
        )

        return RouteCalculationResult(route=route, metrics=metrics)
