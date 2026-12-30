import json
import urllib.error
import urllib.parse
from io import BytesIO
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.routing.exceptions import (
    LocationNotFoundError,
    LocationOutsideUSError,
    MalformedProviderResponseError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from apps.routing.providers.base import GeocodedLocation, NormalizedRoute
from apps.routing.providers.openrouteservice import OpenRouteServiceProvider
from apps.routing.services import RouteCalculationService

NY_COORDS = [-74.006, 40.7128]
CHI_COORDS = [-87.6298, 41.8781]
LA_COORDS = [-118.2437, 34.0522]

SAMPLE_GEOMETRY_COORDS = [
    [-74.006, 40.7128],
    [-78.8784, 42.8864],
    [-81.6944, 41.4993],
    [-87.6298, 41.8781],
]
SAMPLE_BBOX = [-87.6298, 40.7128, -74.006, 42.8864]


class _FakeResponse:
    def __init__(self, payload):
        self._body = (
            payload.encode('utf-8')
            if isinstance(payload, str)
            else json.dumps(payload).encode('utf-8')
        )

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _make_geocode_payload(lon: float, lat: float, label: str, country_a: str = 'USA'):
    return {
        'type': 'FeatureCollection',
        'features': [
            {
                'type': 'Feature',
                'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
                'properties': {
                    'label': label,
                    'country_a': country_a,
                    'country_code': 'US' if country_a == 'USA' else 'CA',
                },
            }
        ],
    }


def _make_directions_payload(distance: float = 1270000.0, duration: float = 26000.0):
    return {
        'type': 'FeatureCollection',
        'bbox': SAMPLE_BBOX,
        'features': [
            {
                'type': 'Feature',
                'bbox': SAMPLE_BBOX,
                'geometry': {
                    'type': 'LineString',
                    'coordinates': SAMPLE_GEOMETRY_COORDS,
                },
                'properties': {
                    'summary': {
                        'distance': distance,
                        'duration': duration,
                    }
                },
            }
        ],
    }


@override_settings(ORS_API_KEY='test-ors-key')
class OpenRouteServiceProviderTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_geocode_address_success_and_us_boundary_param(self):
        captured_requests = []

        def fake_opener(req, timeout=15):
            captured_requests.append((req, timeout))
            return _FakeResponse(_make_geocode_payload(*NY_COORDS, 'New York, NY, USA'))

        provider = OpenRouteServiceProvider(opener=fake_opener)
        loc = provider.geocode_address('New York, NY, USA')

        self.assertEqual(loc.coordinates, tuple(NY_COORDS))
        self.assertEqual(loc.country_code, 'US')
        self.assertEqual(len(captured_requests), 1)
        req, timeout = captured_requests[0]
        self.assertEqual(timeout, 15.0)
        query = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
        self.assertEqual(query['boundary.country'], ['US'])
        self.assertEqual(query['text'], ['New York, NY, USA'])
        self.assertEqual(query['api_key'], ['test-ors-key'])

    def test_geocode_rejects_non_us_country_and_non_us_coordinates(self):
        provider_can = OpenRouteServiceProvider(
            opener=lambda req, timeout=15: _FakeResponse(
                _make_geocode_payload(-79.3832, 43.6532, 'Toronto, ON, Canada', country_a='CAN')
            )
        )
        with self.assertRaises(LocationOutsideUSError):
            provider_can.geocode_address('Toronto, ON, Canada')

        # Even if country property is omitted, coordinates outside US bounds are rejected
        provider_coords = OpenRouteServiceProvider(
            opener=lambda req, timeout=15: _FakeResponse({
                'type': 'FeatureCollection',
                'features': [{
                    'geometry': {'type': 'Point', 'coordinates': [2.3522, 48.8566]},
                    'properties': {'label': 'Paris, France'},
                }],
            })
        )
        with self.assertRaises(LocationOutsideUSError):
            provider_coords.geocode_address('Paris, France')

    def test_geocode_location_not_found(self):
        provider = OpenRouteServiceProvider(
            opener=lambda req, timeout=15: _FakeResponse({'type': 'FeatureCollection', 'features': []})
        )
        with self.assertRaises(LocationNotFoundError):
            provider.geocode_address('Nonexistent Place 99999')

    def test_calculate_route_normalizes_distance_duration_and_preserves_geometry(self):
        captured = []

        def fake_opener(req, timeout=15):
            captured.append(req)
            return _FakeResponse(_make_directions_payload(distance=1270000.0, duration=26000.0))

        provider = OpenRouteServiceProvider(opener=fake_opener)
        start = GeocodedLocation(address='New York, NY, USA', coordinates=tuple(NY_COORDS))
        finish = GeocodedLocation(address='Chicago, IL, USA', coordinates=tuple(CHI_COORDS))

        route = provider.calculate_route(start, finish)

        self.assertEqual(route.distance_meters, 1270000.0)
        self.assertEqual(route.distance_miles, NormalizedRoute.meters_to_miles(1270000.0))
        self.assertAlmostEqual(route.distance_miles, 789.14, places=2)
        self.assertEqual(route.duration_seconds, 26000.0)
        self.assertAlmostEqual(route.duration_minutes, 433.33, places=2)
        self.assertEqual(route.geometry['type'], 'LineString')
        self.assertEqual(route.geometry['coordinates'], SAMPLE_GEOMETRY_COORDS)
        self.assertEqual(route.bbox, SAMPLE_BBOX)

        req = captured[0]
        self.assertEqual(req.get_method(), 'POST')
        self.assertEqual(req.headers.get('Authorization'), 'test-ors-key')
        sent_body = json.loads(req.data.decode('utf-8'))
        self.assertEqual(sent_body['coordinates'], [NY_COORDS, CHI_COORDS])

    def test_provider_handles_timeout_rate_limit_malformed_and_missing_key(self):
        # Missing API key
        unconfigured = OpenRouteServiceProvider(api_key='')
        with self.assertRaises(ProviderConfigurationError):
            unconfigured.geocode_address('Chicago, IL, USA')

        # Timeout
        timeout_provider = OpenRouteServiceProvider(
            opener=lambda req, timeout=15: (_ for _ in ()).throw(TimeoutError('timed out'))
        )
        with self.assertRaises(ProviderTimeoutError):
            timeout_provider.geocode_address('Chicago, IL, USA')

        # Rate limit (HTTP 429)
        rate_err = urllib.error.HTTPError(
            url='https://api.openrouteservice.org/geocode/search',
            code=429,
            msg='Too Many Requests',
            hdrs={},
            fp=BytesIO(b'{"error":"rate limit"}'),
        )
        rate_provider = OpenRouteServiceProvider(
            opener=lambda req, timeout=15: (_ for _ in ()).throw(rate_err)
        )
        with self.assertRaises(ProviderRateLimitError):
            rate_provider.geocode_address('Chicago, IL, USA')

        # Malformed JSON response
        bad_json_provider = OpenRouteServiceProvider(
            opener=lambda req, timeout=15: _FakeResponse('not-valid-json{')
        )
        with self.assertRaises(MalformedProviderResponseError):
            bad_json_provider.geocode_address('Chicago, IL, USA')


@override_settings(ORS_API_KEY='test-ors-key')
class RouteCalculationServiceAndEndpointTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('api:route-calculate')

    def _mock_urlopen_router(self, call_log: list[str]):
        def fake_urlopen(req, timeout=15):
            if '/pelias/v1/search' in req.full_url:
                call_log.append('geocode')
                query = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
                text = query['text'][0]
                if 'New York' in text:
                    return _FakeResponse(_make_geocode_payload(*NY_COORDS, text))
                if 'Chicago' in text:
                    return _FakeResponse(_make_geocode_payload(*CHI_COORDS, text))
                if 'Los Angeles' in text:
                    return _FakeResponse(_make_geocode_payload(*LA_COORDS, text))
                return _FakeResponse({'type': 'FeatureCollection', 'features': []})

            if '/v2/directions/driving-car/geojson' in req.full_url:
                call_log.append('directions')
                return _FakeResponse(_make_directions_payload())

            raise AssertionError(f'Unexpected URL: {req.full_url}')

        return fake_urlopen

    def test_endpoint_calculates_route_and_caches_geocode_and_route(self):
        call_log: list[str] = []
        with patch('urllib.request.urlopen', side_effect=self._mock_urlopen_router(call_log)):
            # 1. Cold request: 2 geocode calls + 1 directions call = 3 external calls
            resp1 = self.client.post(
                self.url,
                data={'start': 'New York, NY, USA', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp1.status_code, status.HTTP_200_OK)
            body = resp1.json()
            self.assertTrue(body['success'])
            self.assertEqual(body['route']['start']['address'], 'New York, NY, USA')
            self.assertEqual(body['route']['start']['coordinates'], NY_COORDS)
            self.assertEqual(body['route']['finish']['address'], 'Chicago, IL, USA')
            self.assertEqual(body['route']['finish']['coordinates'], CHI_COORDS)
            self.assertEqual(body['route']['distance_meters'], 1270000.0)
            self.assertEqual(body['route']['distance_miles'], 789.14)
            self.assertEqual(body['route']['duration_seconds'], 26000.0)
            self.assertEqual(body['route']['duration_minutes'], 433.33)
            self.assertEqual(body['route']['geometry']['type'], 'LineString')
            self.assertEqual(body['route']['geometry']['coordinates'], SAMPLE_GEOMETRY_COORDS)
            self.assertEqual(body['route']['bbox'], SAMPLE_BBOX)
            self.assertEqual(call_log.count('geocode'), 2)
            self.assertEqual(call_log.count('directions'), 1)

            # 2. Exact repeat request: 0 external calls (both geocode and route hit cache)
            call_log.clear()
            resp2 = self.client.post(
                self.url,
                data={'start': 'New York, NY, USA', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp2.status_code, status.HTTP_200_OK)
            self.assertEqual(call_log, [])

            # 3. New route reusing cached Chicago location: only 1 geocode (LA) + 1 directions
            call_log.clear()
            resp3 = self.client.post(
                self.url,
                data={'start': 'Chicago, IL, USA', 'finish': 'Los Angeles, CA, USA'},
                format='json',
            )
            self.assertEqual(resp3.status_code, status.HTTP_200_OK)
            self.assertEqual(call_log, ['geocode', 'directions'])

    def test_cached_geocoding_direct_service_metrics(self):
        call_log: list[str] = []
        with patch('urllib.request.urlopen', side_effect=self._mock_urlopen_router(call_log)):
            service = RouteCalculationService()

            first = service.calculate('New York, NY, USA', 'Chicago, IL, USA')
            self.assertEqual(first.metrics.geocode_api_calls, 2)
            self.assertEqual(first.metrics.directions_api_calls, 1)
            self.assertEqual(first.metrics.total_external_calls, 3)

            # Reverse route: both geocodes hit cache, only 1 directions call needed
            reverse_trip = service.calculate('Chicago, IL, USA', 'New York, NY, USA')
            self.assertEqual(reverse_trip.metrics.geocode_api_calls, 0)
            self.assertEqual(reverse_trip.metrics.geocode_cache_hits, 2)
            self.assertEqual(reverse_trip.metrics.directions_api_calls, 1)
            self.assertEqual(reverse_trip.metrics.total_external_calls, 1)

    def test_validation_missing_and_identical_locations(self):
        resp_missing = self.client.post(
            self.url,
            data={'start': 'New York, NY, USA'},
            format='json',
        )
        self.assertEqual(resp_missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(resp_missing.json()['success'])

        resp_identical = self.client.post(
            self.url,
            data={'start': 'Chicago, IL, USA', 'finish': '  chicago, il, usa '},
            format='json',
        )
        self.assertEqual(resp_identical.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(resp_identical.json()['success'])

    def test_endpoint_maps_external_errors_to_appropriate_http_statuses(self):
        # 1. Location not found -> 400
        with patch(
            'urllib.request.urlopen',
            return_value=_FakeResponse({'type': 'FeatureCollection', 'features': []}),
        ):
            resp = self.client.post(
                self.url,
                data={'start': 'Unknown Town', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(resp.json()['error']['code'], 'location_not_found')

        # 2. Outside USA (both explicit non-US suffix and provider-returned non-US country) -> 400
        resp_suffix = self.client.post(
            self.url,
            data={'start': 'Toronto, ON, Canada', 'finish': 'Chicago, IL, USA'},
            format='json',
        )
        self.assertEqual(resp_suffix.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp_suffix.json()['error']['code'], 'location_outside_us')

        with patch(
            'urllib.request.urlopen',
            return_value=_FakeResponse(
                _make_geocode_payload(-79.3832, 43.6532, 'Toronto, ON', country_a='CAN')
            ),
        ):
            resp = self.client.post(
                self.url,
                data={'start': 'Toronto, ON', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(resp.json()['error']['code'], 'location_outside_us')

        # 3. Timeout -> 504
        with patch('urllib.request.urlopen', side_effect=TimeoutError('timed out')):
            resp = self.client.post(
                self.url,
                data={'start': 'New York, NY, USA', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_504_GATEWAY_TIMEOUT)
            self.assertEqual(resp.json()['error']['code'], 'provider_timeout')

        # 4. External HTTP 500 -> 502
        server_err = urllib.error.HTTPError(
            url='https://api.openrouteservice.org/geocode/search',
            code=500,
            msg='Internal Server Error',
            hdrs={},
            fp=BytesIO(b'{"error":{"message":"upstream failure"}}'),
        )
        with patch('urllib.request.urlopen', side_effect=server_err):
            resp = self.client.post(
                self.url,
                data={'start': 'New York, NY, USA', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_502_BAD_GATEWAY)
            self.assertEqual(resp.json()['error']['code'], 'provider_error')

        # 5. External HTTP 429 -> 429
        rate_err = urllib.error.HTTPError(
            url='https://api.openrouteservice.org/geocode/search',
            code=429,
            msg='Too Many Requests',
            hdrs={},
            fp=BytesIO(b'{}'),
        )
        with patch('urllib.request.urlopen', side_effect=rate_err):
            resp = self.client.post(
                self.url,
                data={'start': 'New York, NY, USA', 'finish': 'Chicago, IL, USA'},
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertEqual(resp.json()['error']['code'], 'rate_limit_exceeded')

    def test_new_mexico_locations_are_accepted_while_mexico_is_rejected(self):
        def fake_nm_urlopen(req, timeout=15):
            if '/pelias/v1/search' in req.full_url:
                query = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
                text = query['text'][0]
                if 'Santa Fe' in text:
                    return _FakeResponse(_make_geocode_payload(-105.9378, 35.6870, text))
                return _FakeResponse(_make_geocode_payload(-106.6504, 35.0844, text))
            if '/v2/directions/driving-car/geojson' in req.full_url:
                return _FakeResponse(_make_directions_payload(distance=100000.0, duration=3600.0))
            raise AssertionError(f'Unexpected URL: {req.full_url}')

        with patch('urllib.request.urlopen', side_effect=fake_nm_urlopen):
            resp = self.client.post(
                self.url,
                data={
                    'start': 'Santa Fe, New Mexico',
                    'finish': 'Albuquerque, New Mexico',
                },
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertTrue(resp.json()['success'])

        for non_us in ('Mexico City, Mexico', 'Mexico'):
            resp_mx = self.client.post(
                self.url,
                data={'start': non_us, 'finish': 'Santa Fe, New Mexico'},
                format='json',
            )
            self.assertEqual(resp_mx.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(resp_mx.json()['error']['code'], 'location_outside_us')

    def test_dense_polyline_is_simplified_for_compact_responses(self):
        dense_coords = [[-100.0 + i * 0.01, 36.0] for i in range(1000)]
        provider = OpenRouteServiceProvider(api_key='test-key')
        start = GeocodedLocation('Start', (-100.0, 36.0), 'Start', 'US')
        finish = GeocodedLocation('Finish', (-90.01, 36.0), 'Finish', 'US')
        normalized = provider.normalize_route_response(
            {
                'type': 'FeatureCollection',
                'bbox': [-100.0, 36.0, -90.01, 36.0],
                'features': [
                    {
                        'geometry': {'type': 'LineString', 'coordinates': dense_coords},
                        'properties': {'summary': {'distance': 900000.0, 'duration': 32000.0}},
                    }
                ],
            },
            start=start,
            finish=finish,
        )
        self.assertEqual(normalized.geometry['coordinates'], [[-100.0, 36.0], [-90.01, 36.0]])
