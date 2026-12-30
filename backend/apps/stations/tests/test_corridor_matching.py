from decimal import Decimal

from django.test import TestCase, override_settings

from apps.stations.models import FuelStation, GeocodingStatus
from apps.stations.services.corridor_matching import (
    find_stations_along_route,
    haversine_miles,
)


class CorridorMatchingTests(TestCase):
    def _create_station(
        self,
        opis_id: int,
        name: str,
        lon: Decimal | None,
        lat: Decimal | None,
        price: str = '3.499',
        state: str = 'OK',
        city: str = 'Tulsa',
    ) -> FuelStation:
        return FuelStation.objects.create(
            opis_id=opis_id,
            name=name,
            address=f'I-44, EXIT {opis_id}',
            city=city,
            state=state,
            rack_id=300,
            retail_price=Decimal(price),
            latitude=lat,
            longitude=lon,
            geocoding_status=(
                GeocodingStatus.SUCCESS
                if lat is not None and lon is not None
                else GeocodingStatus.PENDING
            ),
        )

    def test_corridor_filtering_inside_outside_and_missing_coordinates(self):
        # East-West route segment along lat=36.0 from lon=-96.0 to lon=-95.0 (~55.9 miles)
        geometry = {
            'type': 'LineString',
            'coordinates': [[-96.0, 36.0], [-95.0, 36.0]],
        }

        # ~1.38 miles north of midpoint (-95.5, 36.02) -> INSIDE 5-mile corridor
        inside = self._create_station(
            1, 'INSIDE STOP', Decimal('-95.500000'), Decimal('36.020000')
        )
        # ~10.36 miles north of midpoint (-95.5, 36.15) -> OUTSIDE 5-mile corridor
        outside = self._create_station(
            2, 'OUTSIDE STOP', Decimal('-95.500000'), Decimal('36.150000')
        )
        # Missing coordinates -> safely ignored
        self._create_station(3, 'UNMAPPED STOP', None, None)

        matched_5 = find_stations_along_route(geometry, corridor_miles=5.0)
        self.assertEqual([s.id for s in matched_5], [inside.id])
        self.assertAlmostEqual(matched_5[0].distance_from_route_miles, 1.38, delta=0.1)

        # Expanding corridor to 12 miles captures both geocoded stations
        matched_12 = find_stations_along_route(geometry, corridor_miles=12.0)
        self.assertEqual({s.id for s in matched_12}, {inside.id, outside.id})

    def test_stations_are_ordered_by_mile_marker_across_multi_segment_route(self):
        # Multi-segment L-shaped route:
        # Seg 1: (-96.0, 36.0) -> (-95.0, 36.0) (~55.9 mi East)
        # Seg 2: (-95.0, 36.0) -> (-95.0, 37.0) (~69.1 mi North)
        geometry = {
            'type': 'LineString',
            'coordinates': [
                [-96.0, 36.0],
                [-95.0, 36.0],
                [-95.0, 37.0],
            ],
        }
        seg1_len = haversine_miles(-96.0, 36.0, -95.0, 36.0)

        # Create stations in reverse order of route progression
        s_end = self._create_station(
            30, 'NEAR END', Decimal('-95.010000'), Decimal('36.900000')
        )
        s_turn = self._create_station(
            20, 'NEAR TURN', Decimal('-95.010000'), Decimal('36.050000')
        )
        s_start = self._create_station(
            10, 'NEAR START', Decimal('-95.800000'), Decimal('36.010000')
        )

        matched = find_stations_along_route(geometry, corridor_miles=5.0)
        self.assertEqual([s.id for s in matched], [s_start.id, s_turn.id, s_end.id])

        # Verify mile markers increase monotonically and reflect cumulative segments
        self.assertLess(matched[0].mile_marker, 20.0)
        self.assertGreater(matched[1].mile_marker, seg1_len)
        self.assertGreater(matched[2].mile_marker, seg1_len + 50.0)

    def test_geodesic_longitude_scaling_at_northern_latitude(self):
        # At 45N latitude, 0.10 deg longitude is ~4.89 miles (< 5 mi),
        # whereas naive degree math treating 1 deg lon == 69 mi would falsely say 6.9 mi!
        geometry = {
            'type': 'LineString',
            'coordinates': [[-90.0, 44.5], [-90.0, 45.5]],
        }
        station = self._create_station(
            50, 'NORTHERN STOP', Decimal('-89.900000'), Decimal('45.000000'), state='WI', city='Wausau'
        )
        matched = find_stations_along_route(geometry, corridor_miles=5.0)
        self.assertEqual([s.id for s in matched], [station.id])
        self.assertLess(matched[0].distance_from_route_miles, 5.0)
        self.assertGreater(matched[0].distance_from_route_miles, 4.7)

    def test_no_matching_stations_returns_empty_list(self):
        self._create_station(
            99, 'FAR AWAY', Decimal('-118.243700'), Decimal('34.052200'), state='CA', city='Los Angeles'
        )
        geometry = {
            'type': 'LineString',
            'coordinates': [[-74.006, 40.7128], [-75.1652, 39.9526]],
        }
        matched = find_stations_along_route(geometry, corridor_miles=5.0)
        self.assertEqual(matched, [])

    @override_settings(DEFAULT_CORRIDOR_MILES=2.0)
    def test_default_corridor_miles_is_configurable_via_settings(self):
        geometry = {
            'type': 'LineString',
            'coordinates': [[-96.0, 36.0], [-95.0, 36.0]],
        }
        # ~3.45 miles off route -> excluded when DEFAULT_CORRIDOR_MILES=2.0
        self._create_station(
            60, 'THREE MILES OFF', Decimal('-95.500000'), Decimal('36.050000')
        )
        self.assertEqual(find_stations_along_route(geometry), [])

    def test_spatial_grid_matches_dense_multi_thousand_segment_route_accurately(self):
        # 5,000-point route spanning 5 degrees longitude (~280 miles)
        coords = [[-100.0 + i * 0.001, 36.0] for i in range(5001)]
        geometry = {'type': 'LineString', 'coordinates': coords}
        s1 = self._create_station(
            71, 'MIDPOINT STOP', Decimal('-97.500000'), Decimal('36.010000')
        )
        self._create_station(
            72, 'OUTSIDE STOP', Decimal('-97.500000'), Decimal('36.200000')
        )
        matched = find_stations_along_route(geometry, corridor_miles=5.0)
        self.assertEqual([s.id for s in matched], [s1.id])
        self.assertLess(matched[0].distance_from_route_miles, 1.0)
