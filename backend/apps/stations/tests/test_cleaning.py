import csv
import tempfile
from decimal import Decimal
from pathlib import Path

from django.test import SimpleTestCase

from apps.stations.services.data_cleaning import analyze_csv, clean_station_csv

CSV_HEADER = [
    'OPIS Truckstop ID',
    'Truckstop Name',
    'Address',
    'City',
    'State',
    'Rack ID',
    'Retail Price',
]


def write_temp_csv(rows: list[list[str]], header: list[str] = CSV_HEADER) -> Path:
    tmp = tempfile.NamedTemporaryFile(
        mode='w',
        suffix='.csv',
        newline='',
        encoding='utf-8',
        delete=False,
    )
    writer = csv.writer(tmp)
    writer.writerow(header)
    writer.writerows(rows)
    tmp.close()
    return Path(tmp.name)


class DataCleaningTests(SimpleTestCase):
    def test_csv_parsing_normalizes_whitespace_and_state_codes(self):
        csv_path = write_temp_csv([
            ['7', ' WOODSHED  OF BIG CABIN ', 'I-44, EXIT 283', 'Big Cabin   ', 'ok', '307', '3.00733333'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        records, report = clean_station_csv(csv_path)

        self.assertEqual(report.total_rows, 1)
        self.assertEqual(report.accepted_count, 1)
        self.assertEqual(report.rejected_count, 0)
        self.assertEqual(records[0].name, 'WOODSHED OF BIG CABIN')
        self.assertEqual(records[0].city, 'Big Cabin')
        self.assertEqual(records[0].state, 'OK')
        self.assertEqual(records[0].retail_price, Decimal('3.00733333'))

    def test_exact_duplicate_detection_removes_only_exact_duplicates(self):
        csv_path = write_temp_csv([
            ['105', 'TA SAGINAW', 'I-75, EXIT 144-B', 'Bridgeport', 'MI', '260', '3.269'],
            ['105', 'TA SAGINAW', 'I-75, EXIT 144-B', 'Bridgeport  ', 'mi', '260', '3.2690'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        records, report = clean_station_csv(csv_path)

        self.assertEqual(len(records), 1)
        self.assertEqual(report.exact_duplicates_removed, 1)
        self.assertEqual(report.rejected_count, 1)
        self.assertEqual(report.rejected_records[0].reason_code, 'exact_duplicate')

    def test_repeated_station_ids_with_different_prices_or_names_are_preserved(self):
        csv_path = write_temp_csv([
            ['20', 'PILOT TRAVEL CENTER #1243', 'I-8, EXIT 119', 'Gila Bend', 'AZ', '930', '3.899'],
            ['20', 'PILOT #1243', 'I-8, EXIT 119', 'Gila Bend', 'AZ', '930', '3.899'],
            ['105', 'TA SAGINAW', 'I-75, EXIT 144-B', 'Bridgeport', 'MI', '260', '3.269'],
            ['105', 'TA SAGINAW', 'I-75, EXIT 144-B', 'Bridgeport', 'MI', '260', '3.429'],
            ['999', 'STATION A', '100 MAIN ST', 'Austin', 'TX', '10', '3.100'],
            ['999', 'STATION B', '200 OAK AVE', 'Dallas', 'TX', '20', '3.200'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        records, report = clean_station_csv(csv_path)

        self.assertEqual(len(records), 6)
        self.assertEqual(report.rejected_count, 0)
        self.assertEqual(report.repeated_opis_ids_count, 3)
        self.assertEqual(report.conflicting_opis_summary['name_difference_only'], 1)
        self.assertEqual(report.conflicting_opis_summary['price_difference_only'], 1)
        self.assertEqual(report.conflicting_opis_summary['location_or_rack_conflict'], 1)

    def test_invalid_fuel_prices_are_rejected_with_reasons(self):
        csv_path = write_temp_csv([
            ['1', 'ZERO PRICE', 'I-10', 'Phoenix', 'AZ', '10', '0'],
            ['2', 'NEG PRICE', 'I-10', 'Phoenix', 'AZ', '10', '-2.50'],
            ['3', 'ALPHA PRICE', 'I-10', 'Phoenix', 'AZ', '10', 'N/A'],
            ['4', 'EXTREME PRICE', 'I-10', 'Phoenix', 'AZ', '10', '99.99'],
            ['5', 'VALID', 'I-10', 'Phoenix', 'AZ', '10', '3.499'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        records, report = clean_station_csv(csv_path)

        self.assertEqual(len(records), 1)
        self.assertEqual(report.invalid_price_count, 4)
        self.assertEqual(report.rejected_count, 4)
        self.assertTrue(
            all(r.reason_code == 'invalid_fuel_price' for r in report.rejected_records)
        )

    def test_us_location_filtering_excludes_canadian_provinces_and_invalid_states(self):
        csv_path = write_temp_csv([
            ['10', 'CALGARY STOP', 'HWY 1', 'Calgary', 'AB', '100', '4.199'],
            ['11', 'TORONTO STOP', 'HWY 401', 'Toronto', 'ON', '101', '4.299'],
            ['12', 'UNKNOWN STATE', 'I-5', 'Nowhere', 'ZZ', '102', '3.500'],
            ['13', 'TEXAS STOP', 'I-35', 'Jarrell', 'TX', '595', '2.919'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        records, report = clean_station_csv(csv_path)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].state, 'TX')
        self.assertEqual(report.non_us_excluded, 2)
        self.assertEqual(report.invalid_state_count, 1)
        self.assertEqual(report.rejected_count, 3)

    def test_missing_fields_and_invalid_identifiers_are_rejected(self):
        csv_path = write_temp_csv([
            ['', 'MISSING ID', 'I-10', 'El Paso', 'TX', '10', '3.199'],
            ['abc', 'BAD ID', 'I-10', 'El Paso', 'TX', '10', '3.199'],
            ['15', 'BAD RACK', 'I-10', 'El Paso', 'TX', '0', '3.199'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        records, report = clean_station_csv(csv_path)

        self.assertEqual(len(records), 0)
        self.assertEqual(report.missing_field_count, 1)
        self.assertEqual(report.invalid_identifier_count, 2)

    def test_analyze_csv_generates_summary_metrics(self):
        csv_path = write_temp_csv([
            ['10', 'US ONE', 'I-10', 'Austin', 'TX', '1', '3.000'],
            ['10', 'US ONE', 'I-10', 'Austin', 'TX', '1', '3.000'],
            ['20', 'CA ONE', 'HWY 1', 'Calgary', 'AB', '2', '4.000'],
        ])
        self.addCleanup(csv_path.unlink, missing_ok=True)

        analysis = analyze_csv(csv_path)

        self.assertEqual(analysis['total_records'], 3)
        self.assertEqual(analysis['exact_duplicate_records'], 1)
        self.assertEqual(analysis['unique_station_ids'], 2)
        self.assertEqual(analysis['us_record_count'], 2)
        self.assertEqual(analysis['canadian_record_count'], 1)
        self.assertEqual(analysis['price_stats']['min'], '3.00000000')
        self.assertEqual(analysis['price_stats']['max'], '4.00000000')
