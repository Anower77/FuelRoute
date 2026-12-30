"""Management command: import_fuel_stations <csv_path>."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.stations.services.importer import import_fuel_stations_from_csv


class Command(BaseCommand):
    help = 'Validate, clean, and idempotently batch-import U.S. fuel station CSV data.'

    def add_arguments(self, parser):
        parser.add_argument(
            'csv_path',
            type=str,
            help='Path to the fuel prices CSV file.',
        )
        parser.add_argument(
            '--batch-size',
            type=int,
            default=1000,
            help='Number of rows per bulk_create batch (default: 1000).',
        )
        parser.add_argument(
            '--report-json',
            type=str,
            default='',
            help='Optional path to write the full JSON import & rejection report.',
        )

    def handle(self, *args, **options):
        csv_path = Path(options['csv_path'])
        batch_size = options['batch_size']
        report_json = options['report_json']

        try:
            summary = import_fuel_stations_from_csv(
                csv_path=csv_path,
                batch_size=batch_size,
            )
        except (FileNotFoundError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        cr = summary.cleaning_report
        self.stdout.write(self.style.SUCCESS('=== FuelStation CSV Import Summary ==='))
        self.stdout.write(f'Source CSV:              {summary.csv_path}')
        self.stdout.write(f'Total CSV rows read:     {cr.total_rows}')
        self.stdout.write(f'Accepted US rows:        {cr.accepted_count}')
        self.stdout.write(f'Rejected/excluded rows:  {cr.rejected_count}')
        self.stdout.write(f'  - Non-US locations:    {cr.non_us_excluded}')
        self.stdout.write(f'  - Exact duplicates:    {cr.exact_duplicates_removed}')
        self.stdout.write(f'  - Invalid identifiers: {cr.invalid_identifier_count}')
        self.stdout.write(f'  - Invalid prices:      {cr.invalid_price_count}')
        self.stdout.write(f'  - Missing fields:      {cr.missing_field_count}')
        self.stdout.write(f'  - Invalid state codes: {cr.invalid_state_count}')
        self.stdout.write(f'Newly imported to DB:    {summary.imported_count}')
        self.stdout.write(f'Already existed (skip):  {summary.already_existed_count}')
        self.stdout.write(
            f'Cache-enriched imports:  {summary.cache_enriched_on_import}'
        )
        self.stdout.write(
            f'Repeated OPIS IDs (kept): {cr.repeated_opis_ids_count} '
            f'({cr.conflicting_opis_summary})'
        )

        if report_json:
            out_path = Path(report_json)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(summary.to_dict(include_rejected_records=True), indent=2),
                encoding='utf-8',
            )
            self.stdout.write(f'Detailed JSON report written to: {out_path}')
