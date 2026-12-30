"""
API views for FuelRoute.
"""

from django.conf import settings
from django.db import DatabaseError, connection
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.services import calculate_route_with_stations
from apps.routing.exceptions import RoutingError
from apps.routing.serializers import RouteCalculateRequestSerializer


@api_view(['GET'])
def health_check(request):
    """Verify API availability and PostgreSQL database connectivity."""
    db_status = 'connected'
    http_status = status.HTTP_200_OK
    overall_status = 'ok'

    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1;')
            cursor.fetchone()
    except DatabaseError:
        db_status = 'disconnected'
        overall_status = 'degraded'
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    return Response(
        {
            'status': overall_status,
            'service': 'fuelroute-backend',
            'database': db_status,
        },
        status=http_status,
    )


class RouteWithStationsRequestSerializer(RouteCalculateRequestSerializer):
    corridor_miles = serializers.FloatField(
        required=False,
        min_value=0.1,
    )

    def validate_corridor_miles(self, value):
        max_corridor = float(getattr(settings, 'MAX_CORRIDOR_MILES', 50.0))
        if value > max_corridor:
            raise serializers.ValidationError(
                f'corridor_miles cannot exceed {max_corridor} miles.'
            )
        return value


class RouteCalculateWithStationsView(APIView):
    """
    POST /api/v1/routes/calculate/

    Calculates a U.S. driving route once (with caching) and returns nearby
    fuel stations ordered along the route corridor.
    """

    def post(self, request):
        serializer = RouteWithStationsRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {
                    'success': False,
                    'error': {
                        'code': 'validation_error',
                        'message': 'Invalid route calculation request.',
                        'details': serializer.errors,
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = calculate_route_with_stations(
                start_address=serializer.validated_data['start'],
                finish_address=serializer.validated_data['finish'],
                corridor_miles=serializer.validated_data.get('corridor_miles'),
            )
        except RoutingError as exc:
            return Response(
                {
                    'success': False,
                    'error': {
                        'code': exc.error_code,
                        'message': exc.message,
                    },
                },
                status=exc.status_code,
            )

        return Response(
            {
                'success': True,
                'corridor_miles': result.corridor_miles,
                'station_count': len(result.stations),
                'route': result.route_outcome.route.to_dict(),
                'stations': [s.to_dict() for s in result.stations],
            },
            status=status.HTTP_200_OK,
        )
