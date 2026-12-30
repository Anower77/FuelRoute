from django.contrib import admin

from .models import FuelStation, GeocodingCache


@admin.register(FuelStation)
class FuelStationAdmin(admin.ModelAdmin):
    list_display = (
        'opis_id',
        'name',
        'city',
        'state',
        'rack_id',
        'retail_price',
        'geocoding_status',
        'geocoding_precision',
    )
    list_filter = ('state', 'geocoding_status', 'geocoding_precision')
    search_fields = ('opis_id', 'name', 'city', 'address')
    ordering = ('state', 'city', 'opis_id')


@admin.register(GeocodingCache)
class GeocodingCacheAdmin(admin.ModelAdmin):
    list_display = (
        'address',
        'city',
        'state',
        'provider',
        'status',
        'precision',
        'attempt_count',
        'last_attempted_at',
    )
    list_filter = ('status', 'precision', 'provider', 'state')
    search_fields = ('address', 'city', 'state', 'address_key')
