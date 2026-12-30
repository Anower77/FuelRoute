import tempfile
from decimal import Decimal
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from apps.stations.models import (
    FuelStation,
    GeocodingCache,
    GeocodingPrecision,
    GeocodingStatus,
)
from apps.stations.services.gazetteer import enrich_stations_from_gazetteer


class GazetteerEnrichmentTests(TestCase):
    def _write_csv(self, content: str) -> Path:
        tmp = tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.csv',
            encoding='utf-8',
            delete=False,
        )
        tmp.write(content)
        tmp.close()
        self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))
        return Path(tmp.name)

    def test_enriches_pending_stations_without_overwriting_existing_coords(self):
        existing = FuelStation.objects.create(
            opis_id=35,
            name='ACI TRUCK STOP',
            address='US-46',
            city='Columbia',
            state='NJ',
            rack_id=90,
            retail_price=Decimal('3.07900000'),
            latitude=Decimal('40.925225'),
            longitude=Decimal('-75.091121'),
            geocoding_status=GeocodingStatus.SUCCESS,
            geocoding_precision=GeocodingPrecision.ADDRESS,
        )
        pending = FuelStation.objects.create(
            opis_id=44,
            name='CIRCLE K',
            address='I-35 EXIT 271',
            city='Jarrell',
            state='TX',
            rack_id=595,
            retail_price=Decimal('2.91900000'),
        )
        unmatched = FuelStation.objects.create(
            opis_id=99999,
            name='UNKNOWN STOP',
            address='HWY 1',
            city='Nowhereville',
            state='TX',
            rack_id=1,
            retail_price=Decimal('3.50000000'),
        )

        csv_path = self._write_csv(
            'city,state,latitude,longitude,source\n'
            'Columbia,NJ,40.900000,-75.100000,geonames\n'
            'Jarrell,TX,30.824900,-97.604400,geonames\n'
            'BadCoord,TX,5.000000,-10.000000,invalid\n'
        )

        summary = enrich_stations_from_gazetteer(csv_path)
        self.assertEqual(summary.pending_stations_scanned, 2)
        self.assertEqual(summary.stations_enriched, 1)
        self.assertEqual(summary.stations_unmatched, 1)
        self.assertEqual(summary.cache_entries_created, 1)

        existing.refresh_from_db()
        pending.refresh_from_db()
        unmatched.refresh_from_db()

        # Preserves higher-precision address coordinates
        self.assertEqual(existing.latitude, Decimal('40.925225'))
        self.assertEqual(existing.geocoding_precision, GeocodingPrecision.ADDRESS)

        # Populates pending station and cache
        self.assertEqual(pending.latitude, Decimal('30.824900'))
        self.assertEqual(pending.longitude, Decimal('-97.604400'))
        self.assertEqual(pending.geocoding_status, GeocodingStatus.SUCCESS)
        self.assertEqual(pending.geocoding_precision, GeocodingPrecision.CITY)
        self.assertEqual(GeocodingCache.objects.count(), 1)

        # Re-running is idempotent
        second = enrich_stations_from_gazetteer(csv_path)
        self.assertEqual(second.pending_stations_scanned, 1)
        self.assertEqual(second.stations_enriched, 0)
        self.assertIsNone(unmatched.latitude)

    def test_management_command_runs_cleanly(self):
        FuelStation.objects.create(
            opis_id=85,
            name='DOWNIEVILLE FUEL STOP',
            address='I-70 EXIT 234',
            city='Dumont',
            state='CO',
            rack_id=800,
            retail_price=Decimal('3.45900000'),
        )
        csv_path = self._write_csv(
            'city,state,latitude,longitude,source\n'
            'Dumont,CO,39.764700,-105.600300,geonames\n'
        )
        call_command('enrich_station_coordinates', str(csv_path))
        station = FuelStation.objects.get(opis_id=85)
        self.assertEqual(station.geocoding_status, GeocodingStatus.SUCCESS)
        self.assertEqual(station.latitude, Decimal('39.764700'))
