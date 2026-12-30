"""
URL routing for the FuelRoute REST API (v1).
"""

from django.urls import include, path

from .views import RouteCalculateWithStationsView, RoutePlanView, health_check

app_name = 'api'

urlpatterns = [
    path('health/', health_check, name='health-check'),
    path(
        'routes/plan/',
        RoutePlanView.as_view(),
        name='route-plan',
    ),
    path(
        'routes/calculate/',
        RouteCalculateWithStationsView.as_view(),
        name='route-calculate',
    ),
    path('routes/', include('apps.routing.urls')),
]
