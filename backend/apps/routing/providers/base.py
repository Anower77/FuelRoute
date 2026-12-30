"""Abstract routing provider contract and normalized data structures."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

METERS_PER_MILE = 1609.344


@dataclass(frozen=True)
class GeocodedLocation:
    """Normalized geographic point returned by a geocoding provider."""

    address: str
    coordinates: tuple[float, float]  # [longitude, latitude] (GeoJSON order)
    label: str = ''
    country_code: str = 'US'

    def to_dict(self) -> dict:
        return {
            'address': self.address,
            'coordinates': [self.coordinates[0], self.coordinates[1]],
        }


@dataclass(frozen=True)
class NormalizedRoute:
    """Normalized driving route output independent of external provider schemas."""

    start: GeocodedLocation
    finish: GeocodedLocation
    distance_meters: float
    distance_miles: float
    duration_seconds: float
    duration_minutes: float
    geometry: dict
    bbox: list[float]

    @classmethod
    def meters_to_miles(cls, meters: float) -> float:
        return round(meters / METERS_PER_MILE, 2)

    @classmethod
    def seconds_to_minutes(cls, seconds: float) -> float:
        return round(seconds / 60.0, 2)

    def to_dict(self) -> dict:
        return {
            'start': self.start.to_dict(),
            'finish': self.finish.to_dict(),
            'distance_meters': self.distance_meters,
            'distance_miles': self.distance_miles,
            'duration_seconds': self.duration_seconds,
            'duration_minutes': self.duration_minutes,
            'geometry': self.geometry,
            'bbox': self.bbox,
        }


class BaseRoutingProvider(ABC):
    """Abstract interface for geocoding and route calculation providers."""

    provider_name = 'base'

    @abstractmethod
    def geocode_address(self, address: str) -> GeocodedLocation:
        """Resolve a U.S. address string into coordinates [lon, lat]."""

    @abstractmethod
    def calculate_route(
        self,
        start: GeocodedLocation,
        finish: GeocodedLocation,
    ) -> NormalizedRoute:
        """Calculate a driving route between two resolved U.S. locations."""

    @abstractmethod
    def normalize_route_response(
        self,
        raw_payload: dict,
        start: GeocodedLocation,
        finish: GeocodedLocation,
    ) -> NormalizedRoute:
        """Convert a raw provider response into a ``NormalizedRoute``."""
