import io
import json
import urllib.error
from decimal import Decimal

from django.test import TestCase

from apps.stations.models import (
    FuelStation,
    GeocodingCache,
    GeocodingPrecision,
    GeocodingStatus,
)
from apps.stations.services.geocoding import (
    BaseGeocodingProvider,
    GeocodeResult,
    GeocodingService,
    NominatimGeocodingProvider,
)


class _FakeHTTPResponse:
    def __init__(self, payload: object):
        self._raw = json.dumps(payload).encode('utf-8')

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _StubProvider(BaseGeocodingProvider):
    provider_name = 'stub'

    def __init__(self, responses: dict[tuple[str, str, str], GeocodeResult]):
        self.responses = responses
        self.calls: list[tuple[str, str, str]] = []

    def geocode(self, address: str, city: str, state: str) -> GeocodeResult:
        key = (address, city, state)
        self.calls.append(key)
        return self.responses[key]


class GeocodingPipelineTests(TestCase):
    def test_nominatim_provider_address_then_city_fallback_and_rate_limit(self):
        sleep_calls = []
        clock_ticks = iter([100.0, 100.2, 101.5])
        request_urls = []

        def fake_opener(req, timeout=10):
            request_urls.append(req.full_url)
            if 'q=' in req.full_url:
                return _FakeHTTPResponse([])
            return _FakeHTTPResponse([{'lat': '36.5378651', 'lon': '-95.2213580'}])

        provider = NominatimGeocodingProvider(
            rate_limit_seconds=1.1,
            opener=fake_opener,
            sleep_fn=sleep_calls.append,
            monotonic_fn=lambda: next(clock_ticks),
        )
        result = provider.geocode('I-44, EXIT 283', 'Big Cabin', 'OK')

        self.assertTrue(result.success)
        self.assertEqual(result.precision, GeocodingPrecision.CITY)
        self.assertEqual(result.latitude, Decimal('36.537865'))
        self.assertEqual(result.longitude, Decimal('-95.221358'))
        self.assertEqual(len(request_urls), 2)
        self.assertEqual(len(sleep_calls), 1)
        self.assertAlmostEqual(sleep_calls[0], 0.9, places=4)

    def test_nominatim_provider_handles_network_failure_without_inventing_coords(self):
        def failing_opener(req, timeout=10):
            raise urllib.error.URLError('timed out')

        provider = NominatimGeocodingProvider(
            rate_limit_seconds=1.0,
            opener=failing_opener,
            sleep_fn=lambda _: None,
        )
        result = provider.geocode('I-44, EXIT 283', 'Big Cabin', 'OK')

        self.assertFalse(result.success)
        self.assertIsNone(result.latitude)
        self.assertIsNone(result.longitude)
        self.assertIn('URLError', result.error)

    def test_geocoding_service_caches_results_and_deduplicates_identical_addresses(self):
        # Two stations sharing the exact same address (different prices)
        s1 = FuelStation.objects.create(
            opis_id=105,
            name='TA SAGINAW',
            address='I-75, EXIT 144-B',
            city='Bridgeport',
            state='MI',
            rack_id=260,
            retail_price=Decimal('3.26900000'),
        )
        s2 = FuelStation.objects.create(
            opis_id=105,
            name='TA SAGINAW',
            address='I-75, EXIT 144-B',
            city='Bridgeport',
            state='MI',
            rack_id=260,
            retail_price=Decimal('3.33900000'),
        )
        s_fail = FuelStation.objects.create(
            opis_id=999,
            name='REMOTE STOP',
            address='UNMAPPED EXIT',
            city='Nowhere',
            state='TX',
            rack_id=10,
            retail_price=Decimal('3.50000000'),
        )

        provider = _StubProvider({
            ('I-75, EXIT 144-B', 'Bridgeport', 'MI'): GeocodeResult(
                success=True,
                latitude=Decimal('43.359200'),
                longitude=Decimal('-83.881600'),
                precision=GeocodingPrecision.CITY,
                query_used='city=Bridgeport, state=MI',
            ),
            ('UNMAPPED EXIT', 'Nowhere', 'TX'): GeocodeResult(
                success=False,
                error='No geocoding match found.',
            ),
        })

        service = GeocodingService(provider=provider)
        summary = service.enrich_stations(limit=10)

        # Only 1 provider call for the 2 Bridgeport stations + 1 for Nowhere
        self.assertEqual(len(provider.calls), 2)
        self.assertEqual(summary.addresses_attempted, 2)
        self.assertEqual(summary.addresses_succeeded, 1)
        self.assertEqual(summary.addresses_failed, 1)
        self.assertEqual(summary.stations_updated_success, 2)
        self.assertEqual(summary.stations_updated_failed, 1)

        s1.refresh_from_db()
        s2.refresh_from_db()
        s_fail.refresh_from_db()

        self.assertEqual(s1.geocoding_status, GeocodingStatus.SUCCESS)
        self.assertEqual(s2.geocoding_status, GeocodingStatus.SUCCESS)
        self.assertEqual(s1.latitude, Decimal('43.359200'))
        self.assertEqual(s2.latitude, Decimal('43.359200'))

        self.assertEqual(s_fail.geocoding_status, GeocodingStatus.FAILED)
        self.assertIsNone(s_fail.latitude)
        self.assertIn('No geocoding match', s_fail.geocoding_error)

        # New station at the already-geocoded address uses cache with ZERO provider calls
        s3 = FuelStation.objects.create(
            opis_id=105,
            name='TA SAGINAW TRAVEL CENTER',
            address='I-75, EXIT 144-B',
            city='Bridgeport',
            state='MI',
            rack_id=260,
            retail_price=Decimal('3.42900000'),
        )
        provider.calls.clear()
        summary_cached = service.enrich_stations(limit=10)
        self.assertEqual(len(provider.calls), 0)
        self.assertEqual(summary_cached.cache_hits_applied, 1)
        s3.refresh_from_db()
        self.assertEqual(s3.geocoding_status, GeocodingStatus.SUCCESS)

        # Retry failed record when provider recovers
        provider.responses[('UNMAPPED EXIT', 'Nowhere', 'TX')] = GeocodeResult(
            success=True,
            latitude=Decimal('31.100000'),
            longitude=Decimal('-99.200000'),
            precision=GeocodingPrecision.CITY,
            query_used='retry',
        )
        retry_summary = service.enrich_stations(limit=10, retry_failed=True)
        self.assertEqual(retry_summary.addresses_succeeded, 1)
        s_fail.refresh_from_db()
        self.assertEqual(s_fail.geocoding_status, GeocodingStatus.SUCCESS)
        self.assertEqual(s_fail.latitude, Decimal('31.100000'))
        cache_entry = GeocodingCache.objects.get(city='Nowhere', state='TX')
        self.assertEqual(cache_entry.attempt_count, 2)
