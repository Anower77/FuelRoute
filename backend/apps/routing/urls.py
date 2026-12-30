"""URL routing for the FuelRoute routing module."""

from django.urls import path

from apps.routing.views import RouteCalculateView

app_name = 'routing'

urlpatterns = [
    path('calculate/', RouteCalculateView.as_view(), name='calculate'),
]
