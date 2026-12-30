"""Application-layer composition services combining routing, stations, and optimization."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from apps.optimization.services import (
    FuelOptimizationPlan,
    StationCandidate,
    optimize_fuel_stops,
)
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


@dataclass(frozen=True)
class FullRoutePlanResult:
    route_outcome: RouteCalculationResult
    corridor_miles: float
    nearby_stations_count: int
    optimization_plan: FuelOptimizationPlan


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


def plan_optimal_fuel_route(
    start_address: str,
    finish_address: str,
    corridor_miles: float | None = None,
    max_range_miles: float | None = None,
    fuel_efficiency_mpg: float | None = None,
    route_service: RouteCalculationService | None = None,
) -> FullRoutePlanResult:
    """
    Orchestrate the full FuelRoute pipeline:
      1. Geocode & calculate route (reusing independent geocode/route caches)
      2. Match nearby fuel stations in the route corridor
      3. Run minimum-cost fuel-stop optimization
    """
    route_with_stations = calculate_route_with_stations(
        start_address=start_address,
        finish_address=finish_address,
        corridor_miles=corridor_miles,
        route_service=route_service,
    )

    candidates = [
        StationCandidate(
            station_id=s.id,
            opis_id=s.opis_id,
            name=s.name,
            address=s.address,
            city=s.city,
            state=s.state,
            coordinates=s.coordinates,
            price_per_gallon=s.retail_price,
            mile_marker=s.mile_marker,
            distance_from_route_miles=s.distance_from_route_miles,
        )
        for s in route_with_stations.stations
    ]

    optimization_plan = optimize_fuel_stops(
        total_distance_miles=route_with_stations.route_outcome.route.distance_miles,
        stations=candidates,
        max_range_miles=max_range_miles,
        fuel_efficiency_mpg=fuel_efficiency_mpg,
    )

    return FullRoutePlanResult(
        route_outcome=route_with_stations.route_outcome,
        corridor_miles=route_with_stations.corridor_miles,
        nearby_stations_count=len(route_with_stations.stations),
        optimization_plan=optimization_plan,
    )
