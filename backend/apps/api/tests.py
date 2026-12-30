"""Tests for FuelRoute API endpoints: health check, route calculate, and route plan."""

import json
import urllib.parse
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.db import DatabaseError
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.stations.models import FuelStation, GeocodingStatus


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode('utf-8')

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class HealthCheckTests(APITestCase):
    """Verify the /api/v1/health/ endpoint and CORS headers."""

    def test_health_check_returns_ok_when_database_connected(self):
        url = reverse('api:health-check')
        response = self.client.get(url, HTTP_ORIGIN='http://localhost:5173')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(),
            {
                'status': 'ok',
                'service': 'fuelroute-backend',
                'database': 'connected',
            },
        )
        self.assertEqual(
            response.headers.get('Access-Control-Allow-Origin'),
            'http://localhost:5173',
        )

    @patch('apps.api.views.connection.cursor', side_effect=DatabaseError('DB down'))
    def test_health_check_returns_503_when_database_unavailable(self, _mock_cursor):
        url = reverse('api:health-check')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(
            response.json(),
            {
                'status': 'degraded',
                'service': 'fuelroute-backend',
                'database': 'disconnected',
            },
        )


@override_settings(ORS_API_KEY='test-ors-key')
class RouteWithStationsApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('api:route-calculate')

        self.station_early = FuelStation.objects.create(
            opis_id=7,
            name='WOODSHED OF BIG CABIN',
            address='I-44, EXIT 283 & US-69',
            city='Big Cabin',
            state='OK',
            rack_id=307,
            retail_price=Decimal('3.00733333'),
            latitude=Decimal('36.537865'),
            longitude=Decimal('-95.221358'),
            geocoding_status=GeocodingStatus.SUCCESS,
        )
        self.station_late = FuelStation.objects.create(
            opis_id=28,
            name='LITTLEFIELD EXPRESS #2',
            address='I-540, EXIT 12 & US-71',
            city='Fort Smith',
            state='AR',
            rack_id=645,
            retail_price=Decimal('3.39900000'),
            latitude=Decimal('35.388034'),
            longitude=Decimal('-94.426501'),
            geocoding_status=GeocodingStatus.SUCCESS,
        )
        FuelStation.objects.create(
            opis_id=9,
            name='KWIK TRIP #796',
            address='I-94, EXIT 143',
            city='Tomah',
            state='WI',
            rack_id=420,
            retail_price=Decimal('3.28733333'),
            latitude=Decimal('43.978576'),
            longitude=Decimal('-90.504021'),
            geocoding_status=GeocodingStatus.SUCCESS,
        )

    def test_route_calculate_returns_geometry_and_ordered_corridor_stations(self):
        call_log = []

        def fake_urlopen(req, timeout=15):
            if '/pelias/v1/search' in req.full_url:
                call_log.append('geocode')
                query = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
                text = query['text'][0]
                if 'Big Cabin' in text:
                    coords = [-95.221358, 36.537865]
                else:
                    coords = [-94.426501, 35.388034]
                return _FakeResponse({
                    'type': 'FeatureCollection',
                    'features': [{
                        'geometry': {'type': 'Point', 'coordinates': coords},
                        'properties': {'label': text, 'country_a': 'USA'},
                    }],
                })
            if '/v2/directions/driving-car/geojson' in req.full_url:
                call_log.append('directions')
                return _FakeResponse({
                    'type': 'FeatureCollection',
                    'bbox': [-95.221358, 35.388034, -94.426501, 36.537865],
                    'features': [{
                        'geometry': {
                            'type': 'LineString',
                            'coordinates': [
                                [-95.221358, 36.537865],
                                [-94.800000, 35.950000],
                                [-94.426501, 35.388034],
                            ],
                        },
                        'properties': {
                            'summary': {'distance': 154500.0, 'duration': 6120.0}
                        },
                    }],
                })
            raise AssertionError(f'Unexpected URL: {req.full_url}')

        with patch('urllib.request.urlopen', side_effect=fake_urlopen):
            response = self.client.post(
                self.url,
                data={
                    'start': 'Big Cabin, OK',
                    'finish': 'Fort Smith, AR',
                    'corridor_miles': 5.0,
                },
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        body = response.json()
        self.assertTrue(body['success'])
        self.assertEqual(body['corridor_miles'], 5.0)
        self.assertEqual(body['station_count'], 2)
        self.assertEqual(body['route']['distance_miles'], 96.0)
        self.assertIn('/planner?', body['map_url'])
        self.assertEqual(len(body['stations']), 2)
        self.assertEqual(call_log, ['geocode', 'geocode', 'directions'])

    def test_invalid_corridor_miles_returns_400(self):
        response = self.client.post(
            self.url,
            data={
                'start': 'Big Cabin, OK',
                'finish': 'Fort Smith, AR',
                'corridor_miles': 250,
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.json()['success'])


@override_settings(ORS_API_KEY='test-ors-key')
class RoutePlanEndpointTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('api:route-plan')

    def _mock_ors(
        self,
        coords_path: list[list[float]],
        distance_meters: float,
        duration_seconds: float,
        call_log: list[str],
    ):
        def fake_urlopen(req, timeout=15):
            if '/pelias/v1/search' in req.full_url:
                call_log.append('geocode')
                query = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
                text = query['text'][0]
                pt = coords_path[0] if text == 'Origin City, US' else coords_path[-1]
                return _FakeResponse({
                    'type': 'FeatureCollection',
                    'features': [{
                        'geometry': {'type': 'Point', 'coordinates': pt},
                        'properties': {'label': text, 'country_a': 'USA'},
                    }],
                })
            if '/v2/directions/driving-car/geojson' in req.full_url:
                call_log.append('directions')
                return _FakeResponse({
                    'type': 'FeatureCollection',
                    'bbox': [coords_path[0][0], coords_path[0][1], coords_path[-1][0], coords_path[-1][1]],
                    'features': [{
                        'geometry': {
                            'type': 'LineString',
                            'coordinates': coords_path,
                        },
                        'properties': {
                            'summary': {
                                'distance': distance_meters,
                                'duration': duration_seconds,
                            }
                        },
                    }],
                })
            raise AssertionError(f'Unexpected URL: {req.full_url}')

        return fake_urlopen

    def test_plan_short_route_needs_zero_stops(self):
        call_log = []
        # ~96 miles route (under 500-mile max range)
        coords = [[-95.22, 36.54], [-94.43, 35.39]]
        with patch(
            'urllib.request.urlopen',
            side_effect=self._mock_ors(coords, 154500.0, 6120.0, call_log),
        ):
            response = self.client.post(
                self.url,
                data={'start': 'Origin City, US', 'finish': 'Dest City, US'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        body = response.json()
        self.assertTrue(body['success'])
        self.assertEqual(body['route']['distance_miles'], 96.0)
        self.assertEqual(body['vehicle']['fuel_efficiency_mpg'], 10.0)
        self.assertEqual(body['vehicle']['max_range_miles'], 500.0)
        self.assertEqual(body['fuel_summary']['stops_count'], 0)
        self.assertEqual(body['fuel_summary']['total_fuel_consumed_gallons'], 9.6)
        self.assertEqual(body['fuel_summary']['total_fuel_cost_usd'], 0.0)
        self.assertIn('total_trip_fuel_cost_usd', body['fuel_summary'])
        self.assertIn('/planner?', body['map_url'])
        self.assertEqual(
            body['assumptions']['station_coordinate_precision'],
            'city_centroid_and_sample_address',
        )
        self.assertEqual(body['fuel_stops'], [])
        self.assertIn('assumptions', body)

    def test_plan_long_multi_stop_route_optimizes_stops_and_uses_cache(self):
        # Complex multi-segment route along lat=36.0 from lon=-100.0 to lon=-84.0 (~895 miles)
        # Includes repeated coordinate to verify duplicate-vertex tolerance.
        coords = [
            [-100.0, 36.0],
            [-95.0, 36.0],
            [-95.0, 36.0],
            [-90.0, 36.0],
            [-84.0, 36.0],
        ]
        # Station at ~mile 280 (-95.0, 36.0) cheap ($3.10)
        s1 = FuelStation.objects.create(
            opis_id=1001,
            name='MIDWEST FUEL STOP',
            address='I-40, EXIT 280',
            city='Tulsa',
            state='OK',
            rack_id=10,
            retail_price=Decimal('3.10000000'),
            latitude=Decimal('36.000000'),
            longitude=Decimal('-95.000000'),
            geocoding_status=GeocodingStatus.SUCCESS,
        )
        # Station at ~mile 560 (-90.0, 36.0) moderate ($3.40)
        s2 = FuelStation.objects.create(
            opis_id=1002,
            name='RIVER VALLEY PLAZA',
            address='I-40, EXIT 560',
            city='Memphis',
            state='TN',
            rack_id=20,
            retail_price=Decimal('3.40000000'),
            latitude=Decimal('36.000000'),
            longitude=Decimal('-90.000000'),
            geocoding_status=GeocodingStatus.SUCCESS,
        )
        # Station with missing coordinates (must be safely ignored)
        FuelStation.objects.create(
            opis_id=1003,
            name='UNGEOCODED STOP',
            address='I-40, EXIT 400',
            city='Sallisaw',
            state='OK',
            rack_id=30,
            retail_price=Decimal('2.50000000'),
            latitude=None,
            longitude=None,
            geocoding_status=GeocodingStatus.PENDING,
        )

        # Total route length ~894.5 miles
        distance_meters = 1439600.0
        call_log = []

        with patch(
            'urllib.request.urlopen',
            side_effect=self._mock_ors(coords, distance_meters, 52000.0, call_log),
        ):
            resp1 = self.client.post(
                self.url,
                data={'start': 'Origin City, US', 'finish': 'Dest City, US'},
                format='json',
            )
            self.assertEqual(resp1.status_code, status.HTTP_200_OK)
            self.assertEqual(call_log, ['geocode', 'geocode', 'directions'])

            body = resp1.json()
            self.assertTrue(body['success'])
            self.assertEqual(body['nearby_stations_count'], 2)
            self.assertGreaterEqual(body['fuel_summary']['stops_count'], 1)
            self.assertGreater(body['fuel_summary']['total_fuel_cost_usd'], 0.0)
            self.assertGreater(
                body['fuel_summary']['total_trip_fuel_cost_usd'],
                body['fuel_summary']['total_fuel_cost_usd'],
            )
            self.assertEqual(body['fuel_stops'][0]['station_id'], s1.id)
            self.assertIn('gallons_purchased', body['fuel_stops'][0])
            self.assertIn('cost_usd', body['fuel_stops'][0])

            # Second identical call uses cached geocoding and route (0 external calls)
            call_log.clear()
            resp2 = self.client.post(
                self.url,
                data={'start': 'Origin City, US', 'finish': 'Dest City, US'},
                format='json',
            )
            self.assertEqual(resp2.status_code, status.HTTP_200_OK)
            self.assertEqual(call_log, [])
            self.assertEqual(resp2.json()['fuel_summary'], body['fuel_summary'])

    def test_plan_long_route_with_empty_station_db_returns_422(self):
        coords = [[-100.0, 36.0], [-88.0, 36.0]]
        call_log = []
        with patch(
            'urllib.request.urlopen',
            side_effect=self._mock_ors(coords, 1100000.0, 40000.0, call_log),
        ):
            response = self.client.post(
                self.url,
                data={'start': 'Origin City, US', 'finish': 'Dest City, US'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_422_UNPROCESSABLE_ENTITY)
        self.assertFalse(response.json()['success'])
        self.assertEqual(response.json()['error']['code'], 'infeasible_fuel_route')

    def test_plan_handles_timeout_rate_limit_and_invalid_inputs(self):
        # Missing finish -> 400
        resp_missing = self.client.post(
            self.url,
            data={'start': 'New York, NY, USA'},
            format='json',
        )
        self.assertEqual(resp_missing.status_code, status.HTTP_400_BAD_REQUEST)

        # Timeout -> 504
        with patch('urllib.request.urlopen', side_effect=TimeoutError('timeout')):
            resp_timeout = self.client.post(
                self.url,
                data={'start': 'New York, NY, USA', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp_timeout.status_code, status.HTTP_504_GATEWAY_TIMEOUT)
