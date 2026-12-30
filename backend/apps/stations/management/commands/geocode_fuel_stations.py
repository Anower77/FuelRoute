"""Management command: geocode_fuel_stations."""

from django.core.management.base import BaseCommand

from apps.stations.services.geocoding import GeocodingService


class Command(BaseCommand):
    help = (
        'Enrich FuelStation records with coordinates using the configured '
        'rate-limited, cache-backed geocoding provider.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--limit',
            type=int,
            default=10,
            help='Maximum number of unique un-cached addresses to geocode (default: 10).',
        )
        parser.add_argument(
            '--retry-failed',
            action='store_true',
            help='Include previously failed geocoding addresses.',
        )
        parser.add_argument(
            '--state',
            type=str,
            default='',
            help='Optional 2-letter U.S. state filter (e.g. TX).',
        )

    def handle(self, *args, **options):
        service = GeocodingService()
        summary = service.enrich_stations(
            limit=options['limit'],
            retry_failed=options['retry_failed'],
            state=options['state'] or None,
        )

        self.stdout.write(self.style.SUCCESS('=== FuelStation Geocoding Summary ==='))
        self.stdout.write(f'Cache hits applied:         {summary.cache_hits_applied}')
        self.stdout.write(f'Unique addresses attempted: {summary.addresses_attempted}')
        self.stdout.write(f'Addresses succeeded:        {summary.addresses_succeeded}')
        self.stdout.write(f'Addresses failed:           {summary.addresses_failed}')
        self.stdout.write(
            f'Stations updated (success): {summary.stations_updated_success}'
        )
        self.stdout.write(
            f'Stations updated (failed):  {summary.stations_updated_failed}'
        )
