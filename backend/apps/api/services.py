"""Application-layer composition services combining routing and station lookup."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from apps.routing.services import RouteCalculationResult, RouteCalculationService
from apps.stations.services.corridor_matching import (
    MatchedFuelStation,
    find_stations_along_route,
)


@dataclass(frozen=True)
class RouteWithStationsResult:
    route_outcome: RouteCalculationResult
    stations: list[MatchedFuelStation]
    corridor_miles: float


def calculate_route_with_stations(
    start_address: str,
    finish_address: str,
    corridor_miles: float | None = None,
    route_service: RouteCalculationService | None = None,
) -> RouteWithStationsResult:
    """
    Calculate a driving route once (reusing routing/geocode caches) and find
    all geocoded fuel stations within ``corridor_miles`` of that route.
    """
    effective_corridor = (
        float(corridor_miles)
        if corridor_miles is not None
        else float(getattr(settings, 'DEFAULT_CORRIDOR_MILES', 5.0))
    )

    service = route_service or RouteCalculationService()
    outcome = service.calculate(
        start_address=start_address,
        finish_address=finish_address,
    )
    stations = find_stations_along_route(
        geometry=outcome.route.geometry,
        corridor_miles=effective_corridor,
    )
    return RouteWithStationsResult(
        route_outcome=outcome,
        stations=stations,
        corridor_miles=effective_corridor,
    )
