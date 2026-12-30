from decimal import Decimal
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase

from apps.stations.models import FuelStation, GeocodingStatus
from apps.stations.tests.test_cleaning import write_temp_csv


class FuelStationModelAndImportTests(TestCase):
    def test_model_validation_rejects_invalid_state_price_and_partial_coords(self):
        station = FuelStation(
            opis_id=100,
            name='TEST STOP',
            address='I-10, EXIT 5',
            city='Tucson',
            state='AB',
            rack_id=10,
            retail_price=Decimal('0'),
            latitude=Decimal('32.222600'),
            longitude=None,
        )
        with self.assertRaises(ValidationError) as ctx:
            station.full_clean()

        self.assertIn('state', ctx.exception.message_dict)
        self.assertIn('retail_price', ctx.exception.message_dict)
        self.assertIn('latitude', ctx.exception.message_dict)

    def test_model_allows_repeated_opis_id_with_distinct_price_but_blocks_exact_dup(self):
        FuelStation.objects.create(
            opis_id=105,
            name='TA SAGINAW',
            address='I-75, EXIT 144-B',
            city='Bridgeport',
            state='MI',
            rack_id=260,
            retail_price=Decimal('3.26900000'),
        )
        # Same OPIS ID, different price is allowed
        second = FuelStation.objects.create(
            opis_id=105,
            name='TA SAGINAW',
            address='I-75, EXIT 144-B',
            city='Bridgeport',
            state='MI',
            rack_id=260,
            retail_price=Decimal('3.33900000'),
        )
        self.assertEqual(FuelStation.objects.filter(opis_id=105).count(), 2)
        self.assertIsNotNone(second.id)

        # Identical normalized record triggers DB unique constraint
        with self.assertRaises(IntegrityError):
            FuelStation.objects.create(
                opis_id=105,
                name='TA SAGINAW',
                address='I-75, EXIT 144-B',
                city='Bridgeport',
                state='MI',
                rack_id=260,
                retail_price=Decimal('3.26900000'),
            )

    def test_import_command_batches_records_and_is_idempotent(self):
        csv_path = write_temp_csv([
            ['7', 'WOODSHED OF BIG CABIN', 'I-44, EXIT 283', 'Big Cabin ', 'OK', '307', '3.00733333'],
            ['7', 'WOODSHED OF BIG CABIN', 'I-44, EXIT 283', 'Big Cabin', 'OK', '307', '3.00733333'],
            ['105', 'TA SAGINAW', 'I-75, EXIT 144-B', 'Bridgeport', 'MI', '260', '3.269'],
            ['105', 'TA SAGINAW', 'I-75, EXIT 144-B', 'Bridgeport', 'MI', '260', '3.339'],
            ['99', 'TORONTO STOP', 'HWY 401', 'Toronto', 'ON', '500', '4.259'],
            ['100', 'BAD PRICE', 'I-10', 'Phoenix', 'AZ', '200', '-1.20'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        out1 = StringIO()
        call_command('import_fuel_stations', str(csv_path), batch_size=2, stdout=out1)

        self.assertEqual(FuelStation.objects.count(), 3)
        self.assertIn('Newly imported to DB:    3', out1.getvalue())
        self.assertIn('Rejected/excluded rows:  3', out1.getvalue())

        # Simulate one station already geocoded before re-running import
        station = FuelStation.objects.get(opis_id=7)
        station.latitude = Decimal('36.537865')
        station.longitude = Decimal('-95.221358')
        station.geocoding_status = GeocodingStatus.SUCCESS
        station.save()

        out2 = StringIO()
        call_command('import_fuel_stations', str(csv_path), batch_size=2, stdout=out2)

        self.assertEqual(FuelStation.objects.count(), 3)
        self.assertIn('Newly imported to DB:    0', out2.getvalue())
        self.assertIn('Already existed (skip):  3', out2.getvalue())

        # Existing coordinates must remain preserved after re-import
        station.refresh_from_db()
        self.assertEqual(station.geocoding_status, GeocodingStatus.SUCCESS)
        self.assertEqual(station.latitude, Decimal('36.537865'))
