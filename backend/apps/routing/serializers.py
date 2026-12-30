"""DRF serializers for route calculation endpoints."""

from rest_framework import serializers


class RouteCalculateRequestSerializer(serializers.Serializer):
    start = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=255,
        trim_whitespace=True,
    )
    finish = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=255,
        trim_whitespace=True,
    )

    def validate(self, attrs):
        start = ' '.join(attrs['start'].split())
        finish = ' '.join(attrs['finish'].split())
        if start.lower() == finish.lower():
            raise serializers.ValidationError(
                'Start and destination locations must be different.'
            )
        attrs['start'] = start
        attrs['finish'] = finish
        return attrs
