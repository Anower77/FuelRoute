"""
Minimum-cost fuel-stop optimization along a linear route.

Algorithm:
    Shortest-path / dynamic programming over discrete optimal tank states
    (Dijkstra over ``(station_index, remaining_fuel_miles)``).

    For a route of total length ``D`` miles and vehicle range ``R`` miles
    (``C = R / MPG`` gallon tank), an optimal partial-refueling policy only ever
    needs to arrive at a station with:
      1. ``R - mile_marker`` miles of fuel (reaching directly from start),
      2. ``0`` miles of fuel (exact purchase at previous station to arrive empty), or
      3. ``R - (mile_j - mile_i)`` miles of fuel (filling completely to ``R`` at ``i``).

    At each reachable station ``i`` with arriving fuel ``f``:
      - If destination ``D`` is reachable (``D - m_i <= R``), purchase only
        ``max(0, (D - m_i) - f)`` miles of fuel to finish the trip.
      - For any future reachable station ``j`` (``0 < m_j - m_i <= R``):
          * If ``m_j - m_i >= f``: buy exact fuel ``(m_j - m_i) - f`` to arrive at ``j`` with ``0``.
          * If ``p_i <= p_j`` (or as a general full-tank option): fill tank to ``R`` by
            buying ``R - f`` and arrive at ``j`` with ``R - (m_j - m_i)``.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

from django.conf import settings

from apps.optimization.constants import (
    DEFAULT_STOP_PENALTY_USD,
    DEFAULT_VEHICLE_FUEL_EFFICIENCY_MPG,
    DEFAULT_VEHICLE_MAX_RANGE_MILES,
)
from apps.optimization.exceptions import (
    InfeasibleRouteError,
    InvalidOptimizationInputError,
)

FUEL_EPSILON = 1e-6


@dataclass(frozen=True)
class StationCandidate:
    """Provider-agnostic station input positioned along a route."""

    station_id: int
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    coordinates: tuple[float, float]
    price_per_gallon: float
    mile_marker: float
    distance_from_route_miles: float


@dataclass(frozen=True)
class FuelStopPlan:
    """Recommended refueling stop with purchase quantity and cost."""

    stop_number: int
    station_id: int
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    coordinates: tuple[float, float]
    price_per_gallon: float
    mile_marker: float
    distance_from_route_miles: float
    distance_from_previous_miles: float
    gallons_purchased: float
    cost_usd: float

    def to_dict(self) -> dict:
        return {
            'stop_number': self.stop_number,
            'station_id': self.station_id,
            'opis_id': self.opis_id,
            'name': self.name,
            'address': self.address,
            'city': self.city,
            'state': self.state,
            'coordinates': [self.coordinates[0], self.coordinates[1]],
            'price_per_gallon': self.price_per_gallon,
            'mile_marker': self.mile_marker,
            'distance_from_route_miles': self.distance_from_route_miles,
            'distance_from_previous_miles': self.distance_from_previous_miles,
            'gallons_purchased': self.gallons_purchased,
            'cost_usd': self.cost_usd,
        }


@dataclass(frozen=True)
class FuelOptimizationPlan:
    """Complete optimization outcome including fuel totals and assumptions."""

    total_distance_miles: float
    fuel_efficiency_mpg: float
    max_range_miles: float
    tank_capacity_gallons: float
    total_fuel_consumed_gallons: float
    total_fuel_purchased_gallons: float
    total_fuel_cost_usd: float
    starting_fuel_consumed_gallons: float
    starting_fuel_price_per_gallon: float | None
    total_trip_fuel_cost_usd: float | None
    stops: list[FuelStopPlan]
    assumptions: dict

    def to_dict(self) -> dict:
        return {
            'vehicle': {
                'fuel_efficiency_mpg': self.fuel_efficiency_mpg,
                'max_range_miles': self.max_range_miles,
                'tank_capacity_gallons': self.tank_capacity_gallons,
            },
            'fuel_summary': {
                'total_fuel_consumed_gallons': self.total_fuel_consumed_gallons,
                'total_fuel_purchased_gallons': self.total_fuel_purchased_gallons,
                'total_fuel_cost_usd': self.total_fuel_cost_usd,
                'starting_fuel_consumed_gallons': self.starting_fuel_consumed_gallons,
                'starting_fuel_price_per_gallon': self.starting_fuel_price_per_gallon,
                'total_trip_fuel_cost_usd': self.total_trip_fuel_cost_usd,
                'stops_count': len(self.stops),
            },
            'fuel_stops': [stop.to_dict() for stop in self.stops],
            'assumptions': self.assumptions,
        }


def _deduplicate_colocated_stations(
    stations: list[StationCandidate],
    total_distance_miles: float,
) -> list[StationCandidate]:
    """
    Keep strictly valid en-route stations (``0 < mile_marker < total_distance``)
    and collapse exact same-coordinate duplicates (e.g. multiple price quotes
    for one truckstop) to the lowest valid price at that location.
    """
    best_by_location: dict[tuple[float, float, float], StationCandidate] = {}

    for s in stations:
        if not math.isfinite(s.price_per_gallon) or s.price_per_gallon <= 0:
            continue
        if not (0.0 < s.mile_marker < total_distance_miles):
            continue

        loc_key = (
            round(s.coordinates[0], 6),
            round(s.coordinates[1], 6),
            round(s.mile_marker, 4),
        )
        existing = best_by_location.get(loc_key)
        if existing is None or (
            s.price_per_gallon,
            s.distance_from_route_miles,
            s.station_id,
        ) < (
            existing.price_per_gallon,
            existing.distance_from_route_miles,
            existing.station_id,
        ):
            best_by_location[loc_key] = s

    ordered = list(best_by_location.values())
    ordered.sort(
        key=lambda item: (
            item.mile_marker,
            item.price_per_gallon,
            item.distance_from_route_miles,
            item.station_id,
        )
    )
    return ordered


def _resolve_starting_fuel_price(
    stations: list[StationCandidate],
    max_range_miles: float,
) -> float | None:
    """
    Pick the cheapest valid station near the trip origin to price fuel consumed
    from the starting tank (for ``total_trip_fuel_cost_usd``).
    """
    valid = [
        s
        for s in stations
        if math.isfinite(s.price_per_gallon)
        and s.price_per_gallon > 0
        and math.isfinite(s.mile_marker)
        and s.mile_marker >= 0.0
    ]
    if not valid:
        return None

    near_start_radius = min(max_range_miles, 100.0)
    near_start = [s for s in valid if s.mile_marker <= near_start_radius + FUEL_EPSILON]
    if near_start:
        return round(min(s.price_per_gallon for s in near_start), 4)

    within_first_tank = [s for s in valid if s.mile_marker <= max_range_miles + FUEL_EPSILON]
    if within_first_tank:
        return round(min(s.price_per_gallon for s in within_first_tank), 4)

    return round(min(s.price_per_gallon for s in valid), 4)


def _compute_trip_cost_metrics(
    total_consumed_gallons: float,
    total_purchased_gallons: float,
    en_route_cost_usd: float,
    starting_price_per_gallon: float | None,
) -> tuple[float, float | None]:
    starting_consumed = round(max(0.0, total_consumed_gallons - total_purchased_gallons), 3)
    if starting_price_per_gallon is None:
        return starting_consumed, None
    starting_cost = starting_consumed * starting_price_per_gallon
    return starting_consumed, round(en_route_cost_usd + starting_cost, 2)


def _build_assumptions(
    max_range_miles: float,
    fuel_efficiency_mpg: float,
    tank_capacity_gallons: float,
    stop_penalty_usd: float,
) -> dict:
    return {
        'vehicle_max_range_miles': max_range_miles,
        'fuel_efficiency_mpg': fuel_efficiency_mpg,
        'tank_capacity_gallons': tank_capacity_gallons,
        'starting_fuel_state': 'full_tank',
        'refueling_strategy': 'optimal_partial_refueling',
        'ending_fuel_target_gallons': 0.0,
        'stop_penalty_usd': stop_penalty_usd,
        'station_coordinate_precision': 'city_centroid_and_sample_address',
        'notes': (
            'Vehicle starts with a full tank (500-mile / 50-gallon range). '
            'total_fuel_cost_usd covers en-route fuel purchases only (so trips <= max range '
            'show $0.00 en-route purchase), while total_trip_fuel_cost_usd also prices '
            'consumed starting-tank fuel at the cheapest station near the start. '
            'A small per-stop optimization penalty discourages trivial micro-purchases. '
            'Station coordinates are primarily city centroids rather than exact street/exit '
            'addresses, so the 5-mile corridor and distance_from_route_miles are approximate '
            'and a suggested station may sit farther from the highway than shown.'
        ),
    }


def _explain_infeasibility(
    total_distance_miles: float,
    stations: list[StationCandidate],
    max_range_miles: float,
) -> str:
    if not stations:
        return (
            f'Route is {total_distance_miles:.2f} miles, exceeding the vehicle '
            f'range of {max_range_miles:.1f} miles, and no geocoded fuel stations '
            f'were found along the route corridor.'
        )

    first_mile = stations[0].mile_marker
    if first_mile > max_range_miles + FUEL_EPSILON:
        return (
            f'First fuel station is at mile {first_mile:.2f}, which exceeds '
            f'the maximum vehicle range of {max_range_miles:.1f} miles from the start.'
        )

    prev_mile = 0.0
    for s in stations:
        gap = s.mile_marker - prev_mile
        if gap > max_range_miles + FUEL_EPSILON:
            return (
                f'Fuel gap of {gap:.2f} miles between mile {prev_mile:.2f} and '
                f'mile {s.mile_marker:.2f} exceeds the maximum vehicle range of '
                f'{max_range_miles:.1f} miles.'
            )
        prev_mile = s.mile_marker

    end_gap = total_distance_miles - prev_mile
    if end_gap > max_range_miles + FUEL_EPSILON:
        return (
            f'Final leg of {end_gap:.2f} miles from last station at mile '
            f'{prev_mile:.2f} to destination ({total_distance_miles:.2f} mi) '
            f'exceeds the maximum vehicle range of {max_range_miles:.1f} miles.'
        )

    return (
        f'Unable to complete the {total_distance_miles:.2f}-mile route within '
        f'a {max_range_miles:.1f}-mile range using available stations.'
    )


def optimize_fuel_stops(
    total_distance_miles: float,
    stations: list[StationCandidate],
    max_range_miles: float | None = None,
    fuel_efficiency_mpg: float | None = None,
    stop_penalty_usd: float | None = None,
) -> FuelOptimizationPlan:
    """
    Find the minimum-cost sequence of reachable fuel stops along a route.
    """
    if max_range_miles is None:
        max_range_miles = float(
            getattr(settings, 'VEHICLE_MAX_RANGE_MILES', DEFAULT_VEHICLE_MAX_RANGE_MILES)
        )
    else:
        max_range_miles = float(max_range_miles)

    if fuel_efficiency_mpg is None:
        fuel_efficiency_mpg = float(
            getattr(
                settings,
                'VEHICLE_FUEL_EFFICIENCY_MPG',
                DEFAULT_VEHICLE_FUEL_EFFICIENCY_MPG,
            )
        )
    else:
        fuel_efficiency_mpg = float(fuel_efficiency_mpg)

    if stop_penalty_usd is None:
        stop_penalty_usd = float(
            getattr(
                settings,
                'FUEL_OPTIMIZATION_STOP_PENALTY_USD',
                DEFAULT_STOP_PENALTY_USD,
            )
        )
    else:
        stop_penalty_usd = float(stop_penalty_usd)

    total_distance_miles = float(total_distance_miles)
    if not math.isfinite(total_distance_miles) or total_distance_miles <= 0:
        raise InvalidOptimizationInputError('total_distance_miles must be greater than 0.')
    if not math.isfinite(max_range_miles) or max_range_miles <= 0:
        raise InvalidOptimizationInputError('max_range_miles must be greater than 0.')
    if not math.isfinite(fuel_efficiency_mpg) or fuel_efficiency_mpg <= 0:
        raise InvalidOptimizationInputError('fuel_efficiency_mpg must be greater than 0.')
    if not math.isfinite(stop_penalty_usd) or stop_penalty_usd < 0:
        raise InvalidOptimizationInputError('stop_penalty_usd cannot be negative.')

    tank_capacity_gallons = round(max_range_miles / fuel_efficiency_mpg, 4)
    total_consumed_gallons = round(total_distance_miles / fuel_efficiency_mpg, 3)
    starting_fuel_price = _resolve_starting_fuel_price(stations, max_range_miles)
    assumptions = _build_assumptions(
        max_range_miles=max_range_miles,
        fuel_efficiency_mpg=fuel_efficiency_mpg,
        tank_capacity_gallons=tank_capacity_gallons,
        stop_penalty_usd=stop_penalty_usd,
    )

    # Short route within single-tank range: 0 unnecessary stops
    if total_distance_miles <= max_range_miles + FUEL_EPSILON:
        starting_consumed, total_trip_cost = _compute_trip_cost_metrics(
            total_consumed_gallons=total_consumed_gallons,
            total_purchased_gallons=0.0,
            en_route_cost_usd=0.0,
            starting_price_per_gallon=starting_fuel_price,
        )
        return FuelOptimizationPlan(
            total_distance_miles=round(total_distance_miles, 2),
            fuel_efficiency_mpg=fuel_efficiency_mpg,
            max_range_miles=max_range_miles,
            tank_capacity_gallons=tank_capacity_gallons,
            total_fuel_consumed_gallons=total_consumed_gallons,
            total_fuel_purchased_gallons=0.0,
            total_fuel_cost_usd=0.0,
            starting_fuel_consumed_gallons=starting_consumed,
            starting_fuel_price_per_gallon=starting_fuel_price,
            total_trip_fuel_cost_usd=total_trip_cost,
            stops=[],
            assumptions=assumptions,
        )

    ordered_stations = _deduplicate_colocated_stations(stations, total_distance_miles)
    if not ordered_stations:
        raise InfeasibleRouteError(
            _explain_infeasibility(total_distance_miles, [], max_range_miles)
        )

    # Check structural feasibility early for clear diagnostic errors
    prev_m = 0.0
    for s in ordered_stations:
        if s.mile_marker - prev_m > max_range_miles + FUEL_EPSILON:
            raise InfeasibleRouteError(
                _explain_infeasibility(total_distance_miles, ordered_stations, max_range_miles)
            )
        prev_m = s.mile_marker
    if total_distance_miles - prev_m > max_range_miles + FUEL_EPSILON:
        raise InfeasibleRouteError(
            _explain_infeasibility(total_distance_miles, ordered_stations, max_range_miles)
        )

    n = len(ordered_stations)
    dest_idx = n

    # State: (cost_usd, idx, fuel_miles_key)
    # idx == -1 represents start (mile 0, full tank); idx == dest_idx is destination
    best_cost: dict[tuple[int, float], float] = {}
    parent: dict[tuple[int, float], tuple[tuple[int, float] | None, float]] = {}

    def _quant(val: float) -> float:
        return round(max(0.0, val), 4)

    pq: list[tuple[float, int, float]] = []

    # Initial transitions from Start (mile 0, full tank = max_range_miles)
    for j in range(n):
        dist = ordered_stations[j].mile_marker
        if dist > max_range_miles + FUEL_EPSILON:
            break
        arr_fuel = _quant(max_range_miles - dist)
        state = (j, arr_fuel)
        if state not in best_cost:
            best_cost[state] = 0.0
            parent[state] = (None, 0.0)
            heapq.heappush(pq, (0.0, j, arr_fuel))

    winning_state: tuple[int, float] | None = None

    while pq:
        cost, idx, fuel = heapq.heappop(pq)
        state = (idx, fuel)
        if cost > best_cost.get(state, math.inf) + 1e-9:
            continue

        if idx == dest_idx:
            winning_state = state
            break

        station = ordered_stations[idx]
        m_i = station.mile_marker
        price = station.price_per_gallon

        # Option A: Finish directly from station i if destination is within range
        dist_to_dest = total_distance_miles - m_i
        if dist_to_dest <= max_range_miles + FUEL_EPSILON:
            buy_miles = max(0.0, dist_to_dest - fuel)
            buy_gallons = buy_miles / fuel_efficiency_mpg
            penalty = stop_penalty_usd if buy_gallons > 1e-5 else 0.0
            new_cost = cost + buy_gallons * price + penalty
            dest_state = (dest_idx, 0.0)
            if new_cost < best_cost.get(dest_state, math.inf) - 1e-9:
                best_cost[dest_state] = new_cost
                parent[dest_state] = (state, buy_gallons)
                heapq.heappush(pq, (new_cost, dest_idx, 0.0))

        # Option B: Advance to a reachable downstream station j
        for j in range(idx + 1, n):
            m_j = ordered_stations[j].mile_marker
            leg = m_j - m_i
            if leg <= 0:
                continue
            if leg > max_range_miles + FUEL_EPSILON:
                break

            # B1: Buy just enough (or 0) to arrive at j with 0 fuel
            if fuel <= leg + FUEL_EPSILON:
                buy_miles = max(0.0, leg - fuel)
                buy_gallons = buy_miles / fuel_efficiency_mpg
                penalty = stop_penalty_usd if buy_gallons > 1e-5 else 0.0
                new_cost = cost + buy_gallons * price + penalty
                next_state = (j, 0.0)
                if new_cost < best_cost.get(next_state, math.inf) - 1e-9:
                    best_cost[next_state] = new_cost
                    parent[next_state] = (state, buy_gallons)
                    heapq.heappush(pq, (new_cost, j, 0.0))
            else:
                # Already have enough fuel to pass station i without buying
                arr_fuel = _quant(fuel - leg)
                next_state = (j, arr_fuel)
                if cost < best_cost.get(next_state, math.inf) - 1e-9:
                    best_cost[next_state] = cost
                    parent[next_state] = (state, 0.0)
                    heapq.heappush(pq, (cost, j, arr_fuel))

            # B2: Fill tank to full range at station i
            if fuel < max_range_miles - FUEL_EPSILON:
                buy_miles = max_range_miles - fuel
                buy_gallons = buy_miles / fuel_efficiency_mpg
                new_cost = cost + buy_gallons * price + stop_penalty_usd
                arr_fuel = _quant(max_range_miles - leg)
                next_state = (j, arr_fuel)
                if new_cost < best_cost.get(next_state, math.inf) - 1e-9:
                    best_cost[next_state] = new_cost
                    parent[next_state] = (state, buy_gallons)
                    heapq.heappush(pq, (new_cost, j, arr_fuel))

    if winning_state is None:
        raise InfeasibleRouteError(
            _explain_infeasibility(total_distance_miles, ordered_stations, max_range_miles)
        )

    # Reconstruct selected stops (emitting only stations where fuel was actually bought)
    raw_steps: list[tuple[int, float]] = []
    cur: tuple[int, float] | None = winning_state
    while cur is not None:
        prev_state, bought_gallons = parent[cur]
        if prev_state is not None and bought_gallons > 1e-5:
            raw_steps.append((prev_state[0], bought_gallons))
        cur = prev_state

    raw_steps.reverse()

    stops: list[FuelStopPlan] = []
    prev_stop_mile = 0.0
    total_purchased = 0.0
    total_cost = 0.0

    for stop_num, (station_idx, bought_gallons) in enumerate(raw_steps, start=1):
        s = ordered_stations[station_idx]
        gallons_rounded = round(bought_gallons, 3)
        cost_rounded = round(gallons_rounded * s.price_per_gallon, 2)
        dist_from_prev = round(s.mile_marker - prev_stop_mile, 2)
        prev_stop_mile = s.mile_marker

        total_purchased += gallons_rounded
        total_cost += cost_rounded

        stops.append(
            FuelStopPlan(
                stop_number=stop_num,
                station_id=s.station_id,
                opis_id=s.opis_id,
                name=s.name,
                address=s.address,
                city=s.city,
                state=s.state,
                coordinates=s.coordinates,
                price_per_gallon=round(s.price_per_gallon, 4),
                mile_marker=round(s.mile_marker, 2),
                distance_from_route_miles=round(s.distance_from_route_miles, 2),
                distance_from_previous_miles=dist_from_prev,
                gallons_purchased=gallons_rounded,
                cost_usd=cost_rounded,
            )
        )

    total_purchased_rounded = round(total_purchased, 3)
    total_cost_rounded = round(total_cost, 2)
    starting_consumed, total_trip_cost = _compute_trip_cost_metrics(
        total_consumed_gallons=total_consumed_gallons,
        total_purchased_gallons=total_purchased_rounded,
        en_route_cost_usd=total_cost_rounded,
        starting_price_per_gallon=starting_fuel_price,
    )

    return FuelOptimizationPlan(
        total_distance_miles=round(total_distance_miles, 2),
        fuel_efficiency_mpg=fuel_efficiency_mpg,
        max_range_miles=max_range_miles,
        tank_capacity_gallons=tank_capacity_gallons,
        total_fuel_consumed_gallons=total_consumed_gallons,
        total_fuel_purchased_gallons=total_purchased_rounded,
        total_fuel_cost_usd=total_cost_rounded,
        starting_fuel_consumed_gallons=starting_consumed,
        starting_fuel_price_per_gallon=starting_fuel_price,
        total_trip_fuel_cost_usd=total_trip_cost,
        stops=stops,
        assumptions=assumptions,
    )
