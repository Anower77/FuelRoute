"""Management command: enrich_station_coordinates."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.stations.services.gazetteer import enrich_stations_from_gazetteer


class Command(BaseCommand):
    help = (
        'Batch-enrich pending FuelStation coordinates from a local U.S. '
        'city/state gazetteer CSV without external API calls.'
    )

    def add_arguments(self, parser):
        default_candidates = [
            Path('/data/us_city_coordinates.csv'),
            Path(settings.BASE_DIR).parent / 'data' / 'us_city_coordinates.csv',
        ]
        default_path = next(
            (str(p) for p in default_candidates if p.is_file()),
            str(default_candidates[-1]),
        )
        parser.add_argument(
            'csv_path',
            nargs='?',
            type=str,
            default=default_path,
            help='Path to the U.S. city coordinates CSV file.',
        )
        parser.add_argument(
            '--batch-size',
            type=int,
            default=1000,
            help='Batch size for bulk database updates (default: 1000).',
        )
        parser.add_argument(
            '--state',
            type=str,
            default='',
            help='Optional 2-letter U.S. state filter.',
        )

    def handle(self, *args, **options):
        try:
            summary = enrich_stations_from_gazetteer(
                csv_path=options['csv_path'],
                batch_size=options['batch_size'],
                state=options['state'] or None,
            )
        except (FileNotFoundError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS('=== FuelStation Coordinate Enrichment Summary ===')
        )
        self.stdout.write(f'Gazetteer CSV:            {summary.gazetteer_path}')
        self.stdout.write(
            f'Gazetteer keys loaded:    {summary.gazetteer_entries_loaded}'
        )
        self.stdout.write(
            f'Pending stations scanned: {summary.pending_stations_scanned}'
        )
        self.stdout.write(f'Stations enriched:        {summary.stations_enriched}')
        self.stdout.write(f'Stations unmatched:       {summary.stations_unmatched}')
        self.stdout.write(
            f'Cache entries created:    {summary.cache_entries_created}'
        )
