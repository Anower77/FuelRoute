"""API views for route calculation."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.routing.exceptions import RoutingError
from apps.routing.serializers import RouteCalculateRequestSerializer
from apps.routing.services import RouteCalculationService


class RouteCalculateView(APIView):
    """POST /api/v1/routes/calculate/ — compute a driving route in the USA."""

    service_class = RouteCalculationService

    def post(self, request):
        serializer = RouteCalculateRequestSerializer(data=request.data)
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

        service = self.service_class()
        try:
            outcome = service.calculate(
                start_address=serializer.validated_data['start'],
                finish_address=serializer.validated_data['finish'],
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
                'route': outcome.route.to_dict(),
            },
            status=status.HTTP_200_OK,
        )
