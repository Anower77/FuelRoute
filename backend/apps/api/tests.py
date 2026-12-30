"""Tests for FuelRoute Phase 1 health check and Phase 4 combined route + station API."""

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
        # Station far outside corridor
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
            if '/geocode/search' in req.full_url:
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
        self.assertEqual(len(body['stations']), 2)

        first, second = body['stations']
        self.assertEqual(first['name'], 'WOODSHED OF BIG CABIN')
        self.assertEqual(first['address'], 'I-44, EXIT 283 & US-69')
        self.assertAlmostEqual(first['retail_price'], 3.0073, places=4)
        self.assertEqual(first['coordinates'], [-95.221358, 36.537865])
        self.assertEqual(first['distance_from_route_miles'], 0.0)
        self.assertEqual(first['mile_marker'], 0.0)

        self.assertEqual(second['name'], 'LITTLEFIELD EXPRESS #2')
        self.assertGreater(second['mile_marker'], first['mile_marker'])

        # Only 1 directions request made; no external calls per fuel station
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
