from django.test import SimpleTestCase

from apps.optimization.exceptions import (
    InfeasibleRouteError,
    InvalidOptimizationInputError,
)
from apps.optimization.services import StationCandidate, optimize_fuel_stops


def _candidate(
    station_id: int,
    mile_marker: float,
    price: float,
    lon: float = -95.0,
    lat: float = 36.0,
    name: str | None = None,
) -> StationCandidate:
    return StationCandidate(
        station_id=station_id,
        opis_id=1000 + station_id,
        name=name or f'STATION #{station_id}',
        address=f'I-40, EXIT {station_id}',
        city='Testville',
        state='OK',
        coordinates=(lon, lat),
        price_per_gallon=price,
        mile_marker=mile_marker,
        distance_from_route_miles=0.5,
    )


class FuelOptimizationTests(SimpleTestCase):
    def test_short_route_within_range_requires_zero_stops(self):
        stations = [_candidate(1, 200.0, 3.10)]
        plan = optimize_fuel_stops(total_distance_miles=350.0, stations=stations)

        self.assertEqual(plan.fuel_efficiency_mpg, 10.0)
        self.assertEqual(plan.max_range_miles, 500.0)
        self.assertEqual(plan.tank_capacity_gallons, 50.0)
        self.assertEqual(plan.total_fuel_consumed_gallons, 35.0)
        self.assertEqual(plan.total_fuel_purchased_gallons, 0.0)
        self.assertEqual(plan.total_fuel_cost_usd, 0.0)
        self.assertEqual(plan.starting_fuel_consumed_gallons, 35.0)
        self.assertEqual(plan.starting_fuel_price_per_gallon, 3.10)
        self.assertAlmostEqual(plan.total_trip_fuel_cost_usd, 108.50, places=2)
        self.assertEqual(plan.stops, [])

    def test_partial_refueling_fills_at_cheaper_early_station_before_expensive_station(self):
        # Start (500 mi tank) -> A(200, $3.00) -> B(450, $3.80) -> Dest(789)
        # Optimal: fill to 500 at A (buy 20 gal = $60.00), then buy 8.9 gal at B ($33.82) = $93.82
        stations = [
            _candidate(1, 200.0, 3.00, lon=-95.1),
            _candidate(2, 450.0, 3.80, lon=-94.2),
        ]
        plan = optimize_fuel_stops(total_distance_miles=789.0, stations=stations)

        self.assertEqual(len(plan.stops), 2)
        self.assertEqual(plan.stops[0].station_id, 1)
        self.assertAlmostEqual(plan.stops[0].gallons_purchased, 20.0, places=3)
        self.assertAlmostEqual(plan.stops[0].cost_usd, 60.0, places=2)

        self.assertEqual(plan.stops[1].station_id, 2)
        self.assertAlmostEqual(plan.stops[1].gallons_purchased, 8.9, places=3)
        self.assertAlmostEqual(plan.stops[1].cost_usd, 33.82, places=2)

        self.assertAlmostEqual(plan.total_fuel_purchased_gallons, 28.9, places=3)
        self.assertAlmostEqual(plan.total_fuel_cost_usd, 93.82, places=2)
        self.assertAlmostEqual(plan.total_trip_fuel_cost_usd, 243.82, places=2)
        self.assertAlmostEqual(plan.total_fuel_consumed_gallons, 78.9, places=3)

    def test_expensive_first_station_buys_only_enough_to_reach_cheaper_downstream_station(self):
        # Start -> A(400, $4.00) -> B(600, $2.50) -> Dest(1000)
        # At A (arriving with 100 mi), only buy 10 gal ($40) to arrive at B empty,
        # then buy 40 gal ($100) at cheap B to reach Dest -> total $140.00
        stations = [
            _candidate(1, 400.0, 4.00, lon=-95.0),
            _candidate(2, 600.0, 2.50, lon=-93.0),
        ]
        plan = optimize_fuel_stops(total_distance_miles=1000.0, stations=stations)

        self.assertEqual([s.station_id for s in plan.stops], [1, 2])
        self.assertAlmostEqual(plan.stops[0].gallons_purchased, 10.0, places=3)
        self.assertAlmostEqual(plan.stops[1].gallons_purchased, 40.0, places=3)
        self.assertAlmostEqual(plan.total_fuel_cost_usd, 140.0, places=2)

    def test_multi_stop_route_longer_than_1000_miles(self):
        stations = [
            _candidate(1, 300.0, 3.20, lon=-95.0),
            _candidate(2, 480.0, 3.50, lon=-93.5),
            _candidate(3, 750.0, 3.10, lon=-91.0),
            _candidate(4, 1050.0, 3.30, lon=-88.5),
        ]
        plan = optimize_fuel_stops(total_distance_miles=1300.0, stations=stations)

        self.assertGreaterEqual(len(plan.stops), 2)
        self.assertEqual(
            [s.stop_number for s in plan.stops],
            list(range(1, len(plan.stops) + 1)),
        )
        # Every leg between consecutive stops (and from 0 / to end) must be <= 500 miles
        prev = 0.0
        for stop in plan.stops:
            self.assertLessEqual(stop.mile_marker - prev, 500.0 + 1e-6)
            prev = stop.mile_marker
        self.assertLessEqual(1300.0 - prev, 500.0 + 1e-6)
        self.assertAlmostEqual(plan.total_fuel_purchased_gallons, 80.0, places=2)

    def test_unreachable_cheap_station_is_rejected_as_infeasible(self):
        # Very cheap station at mile 620 is unreachable from start (500-mile max range)
        stations = [_candidate(1, 620.0, 1.99, lon=-92.0)]
        with self.assertRaises(InfeasibleRouteError) as ctx:
            optimize_fuel_stops(total_distance_miles=900.0, stations=stations)

        self.assertIn('500.0', ctx.exception.message)

    def test_no_stations_on_long_route_raises_infeasible(self):
        with self.assertRaises(InfeasibleRouteError):
            optimize_fuel_stops(total_distance_miles=650.0, stations=[])

    def test_colocated_stations_select_lowest_price_without_duplicate_stops(self):
        stations = [
            _candidate(1, 400.0, 3.89, lon=-95.0, lat=36.0, name='EXPENSIVE QUOTE'),
            _candidate(2, 400.0, 3.19, lon=-95.0, lat=36.0, name='CHEAP QUOTE'),
        ]
        plan = optimize_fuel_stops(total_distance_miles=700.0, stations=stations)

        self.assertEqual(len(plan.stops), 1)
        self.assertEqual(plan.stops[0].station_id, 2)
        self.assertAlmostEqual(plan.stops[0].price_per_gallon, 3.19, places=3)
        self.assertAlmostEqual(plan.total_fuel_cost_usd, round(20.0 * 3.19, 2), places=2)

    def test_invalid_optimization_parameters_raise_validation_error(self):
        with self.assertRaises(InvalidOptimizationInputError):
            optimize_fuel_stops(total_distance_miles=0.0, stations=[])
        with self.assertRaises(InvalidOptimizationInputError):
            optimize_fuel_stops(total_distance_miles=100.0, stations=[], max_range_miles=0.0)
        with self.assertRaises(InvalidOptimizationInputError):
            optimize_fuel_stops(total_distance_miles=100.0, stations=[], fuel_efficiency_mpg=-5.0)

    def test_stop_penalty_avoids_tiny_micro_purchase_stops(self):
        # Station 1 at mile 495 ($3.50) and Station 2 at mile 500 ($3.40) to reach mile 700.
        # Buying 0.5 gal at mile 495 just to reach mile 500 saves only $0.05 vs filling at
        # Station 1 directly (or using Station 2 directly when reachable), so stop penalty
        # avoids adding a frivolous extra micro-purchase stop.
        stations = [
            _candidate(1, 495.0, 3.50, lon=-95.0),
            _candidate(2, 500.0, 3.40, lon=-94.9),
        ]
        plan = optimize_fuel_stops(total_distance_miles=700.0, stations=stations)
        self.assertEqual(len(plan.stops), 1)
        self.assertEqual(plan.stops[0].station_id, 2)
        self.assertAlmostEqual(plan.stops[0].gallons_purchased, 20.0, places=3)
