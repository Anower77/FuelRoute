"""OpenRouteService API integration for U.S. geocoding and driving directions."""

from __future__ import annotations

import json
import math
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from django.conf import settings

from apps.routing.exceptions import (
    LocationNotFoundError,
    LocationOutsideUSError,
    MalformedProviderResponseError,
    ProviderCommunicationError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from apps.routing.providers.base import (
    BaseRoutingProvider,
    GeocodedLocation,
    NormalizedRoute,
)

US_COUNTRY_IDENTIFIERS = frozenset({
    'US',
    'USA',
    'UNITED STATES',
    'UNITED STATES OF AMERICA',
})


def _is_finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_within_us_bounds(lon: float, lat: float) -> bool:
    """
    Coarse geographic bounding check covering contiguous U.S., Alaska, Hawaii,
    and U.S. Caribbean/Pacific territories.
    """
    # Contiguous U.S.
    if 24.0 <= lat <= 49.6 and -125.5 <= lon <= -66.5:
        return True
    # Alaska (including Aleutian cross-antimeridian)
    if 51.0 <= lat <= 71.6 and (-180.0 <= lon <= -129.5 or 172.0 <= lon <= 180.0):
        return True
    # Hawaii
    if 18.5 <= lat <= 22.5 and -161.0 <= lon <= -154.5:
        return True
    # Puerto Rico & U.S. Virgin Islands
    if 17.5 <= lat <= 18.7 and -68.0 <= lon <= -64.5:
        return True
    return False


class OpenRouteServiceProvider(BaseRoutingProvider):
    """HTTP client and normalizer for OpenRouteService Geocoding & Directions."""

    provider_name = 'openrouteservice'

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        geocode_url: str | None = None,
        profile: str | None = None,
        timeout_seconds: float | None = None,
        opener: Callable | None = None,
    ):
        self.api_key = (
            api_key
            if api_key is not None
            else getattr(settings, 'ORS_API_KEY', '')
        ).strip()
        self.base_url = (
            base_url
            if base_url is not None
            else getattr(
                settings,
                'ORS_BASE_URL',
                'https://api.heigit.org/openrouteservice',
            )
        ).rstrip('/')
        self.geocode_url = (
            geocode_url
            if geocode_url is not None
            else getattr(
                settings,
                'ORS_GEOCODE_URL',
                'https://api.heigit.org/pelias/v1/search',
            )
        ).rstrip('/')
        self.profile = (
            profile
            if profile is not None
            else getattr(settings, 'ORS_PROFILE', 'driving-car')
        ).strip()
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else getattr(settings, 'ORS_TIMEOUT_SECONDS', 15.0)
        )
        self._opener = opener or urllib.request.urlopen

    def _require_api_key(self) -> str:
        if not self.api_key:
            raise ProviderConfigurationError(
                'OpenRouteService API key is not configured on the server.'
            )
        return self.api_key

    def _execute_request(self, request: urllib.request.Request) -> dict:
        try:
            with self._opener(request, timeout=self.timeout_seconds) as response:
                raw_bytes = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise ProviderRateLimitError(
                    'OpenRouteService rate limit exceeded. Please try again shortly.'
                ) from exc
            detail = ''
            try:
                body = exc.read().decode('utf-8', errors='replace')
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    err = parsed.get('error')
                    if isinstance(err, dict):
                        detail = str(err.get('message') or err)
                    elif err:
                        detail = str(err)
            except Exception:
                detail = ''
            msg = f'OpenRouteService returned HTTP {exc.code}.'
            if detail:
                msg = f'{msg} {detail}'
            raise ProviderCommunicationError(msg) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ProviderTimeoutError(
                'OpenRouteService request timed out.'
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderTimeoutError(
                    'OpenRouteService request timed out.'
                ) from exc
            raise ProviderCommunicationError(
                f'Unable to reach OpenRouteService: {exc.reason}'
            ) from exc
        except OSError as exc:
            raise ProviderCommunicationError(
                f'Network error communicating with OpenRouteService: {exc}'
            ) from exc

        try:
            payload = json.loads(raw_bytes.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MalformedProviderResponseError(
                'OpenRouteService returned invalid JSON.'
            ) from exc

        if not isinstance(payload, dict):
            raise MalformedProviderResponseError(
                'OpenRouteService response must be a JSON object.'
            )
        return payload

    def geocode_address(self, address: str) -> GeocodedLocation:
        api_key = self._require_api_key()
        params = urllib.parse.urlencode({
            'api_key': api_key,
            'text': address,
            'boundary.country': 'US',
            'size': 1,
        })
        url = f'{self.geocode_url}?{params}'
        request = urllib.request.Request(
            url,
            method='GET',
            headers={'Accept': 'application/json'},
        )
        payload = self._execute_request(request)

        features = payload.get('features')
        if not isinstance(features, list):
            raise MalformedProviderResponseError(
                'Geocoding response is missing features list.'
            )
        if not features:
            raise LocationNotFoundError(
                f"Unable to locate '{address}' within the United States."
            )

        feature = features[0]
        if not isinstance(feature, dict):
            raise MalformedProviderResponseError('Malformed geocoding feature item.')

        props = feature.get('properties') or {}
        if not isinstance(props, dict):
            raise MalformedProviderResponseError('Malformed geocoding properties.')

        for key in ('country_a', 'country_code', 'country'):
            val = props.get(key)
            if val is not None and str(val).strip().upper() not in US_COUNTRY_IDENTIFIERS:
                raise LocationOutsideUSError(
                    f"Location '{address}' resolved outside the United States ({val})."
                )

        geometry = feature.get('geometry')
        if not isinstance(geometry, dict):
            raise MalformedProviderResponseError('Geocoding feature missing geometry.')
        coords = geometry.get('coordinates')
        if (
            not isinstance(coords, list)
            or len(coords) < 2
            or not _is_finite_number(coords[0])
            or not _is_finite_number(coords[1])
        ):
            raise MalformedProviderResponseError(
                'Geocoding feature contains invalid coordinates.'
            )

        lon = float(coords[0])
        lat = float(coords[1])
        if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
            raise MalformedProviderResponseError(
                'Geocoding coordinates are outside valid WGS84 bounds.'
            )
        if not _is_within_us_bounds(lon, lat):
            raise LocationOutsideUSError(
                f"Resolved coordinates for '{address}' lie outside the United States."
            )

        return GeocodedLocation(
            address=address,
            coordinates=(round(lon, 6), round(lat, 6)),
            label=str(props.get('label') or address),
            country_code='US',
        )

    def calculate_route(
        self,
        start: GeocodedLocation,
        finish: GeocodedLocation,
    ) -> NormalizedRoute:
        api_key = self._require_api_key()
        url = f'{self.base_url}/v2/directions/{self.profile}/geojson'
        body = json.dumps({
            'coordinates': [
                [start.coordinates[0], start.coordinates[1]],
                [finish.coordinates[0], finish.coordinates[1]],
            ],
            'instructions': False,
        }).encode('utf-8')
        request = urllib.request.Request(
            url,
            data=body,
            method='POST',
            headers={
                'Authorization': api_key,
                'Content-Type': 'application/json; charset=utf-8',
                'Accept': 'application/json, application/geo+json',
            },
        )
        payload = self._execute_request(request)
        return self.normalize_route_response(payload, start=start, finish=finish)

    def normalize_route_response(
        self,
        raw_payload: dict,
        start: GeocodedLocation,
        finish: GeocodedLocation,
    ) -> NormalizedRoute:
        if not isinstance(raw_payload, dict):
            raise MalformedProviderResponseError('Directions payload must be an object.')

        features = raw_payload.get('features')
        if not isinstance(features, list) or not features:
            raise MalformedProviderResponseError(
                'Directions response does not contain any route features.'
            )

        feature = features[0]
        if not isinstance(feature, dict):
            raise MalformedProviderResponseError('Malformed route feature entry.')

        geometry = feature.get('geometry')
        if (
            not isinstance(geometry, dict)
            or geometry.get('type') != 'LineString'
            or not isinstance(geometry.get('coordinates'), list)
            or not geometry['coordinates']
        ):
            raise MalformedProviderResponseError(
                'Route feature is missing a valid LineString geometry.'
            )

        properties = feature.get('properties')
        if not isinstance(properties, dict):
            raise MalformedProviderResponseError('Route feature is missing properties.')

        summary = properties.get('summary')
        if not isinstance(summary, dict):
            raise MalformedProviderResponseError('Route feature is missing summary.')

        distance = summary.get('distance')
        duration = summary.get('duration')
        if (
            not _is_finite_number(distance)
            or not _is_finite_number(duration)
            or distance < 0
            or duration < 0
        ):
            raise MalformedProviderResponseError(
                'Route summary contains invalid distance or duration.'
            )

        bbox = feature.get('bbox') if feature.get('bbox') is not None else raw_payload.get('bbox')
        if bbox is None:
            bbox = []
        elif not isinstance(bbox, list) or not all(_is_finite_number(v) for v in bbox):
            raise MalformedProviderResponseError('Route response contains malformed bbox.')

        distance_meters = round(float(distance), 2)
        duration_seconds = round(float(duration), 2)
        coordinates = _simplify_linestring_coords(geometry['coordinates'])

        return NormalizedRoute(
            start=start,
            finish=finish,
            distance_meters=distance_meters,
            distance_miles=NormalizedRoute.meters_to_miles(distance_meters),
            duration_seconds=duration_seconds,
            duration_minutes=NormalizedRoute.seconds_to_minutes(duration_seconds),
            geometry={
                'type': 'LineString',
                'coordinates': coordinates,
            },
            bbox=[float(v) for v in bbox],
        )


def _simplify_linestring_coords(
    coords: list,
    tolerance_deg: float = 0.0008,
    min_points_to_simplify: int = 200,
) -> list:
    """
    Compress dense route polylines using iterative Ramer-Douglas-Peucker while
    leaving short routes untouched. Reduces multi-thousand-point responses from
    ~1+ MB down to tens of kilobytes without distorting corridor matching.
    """
    if len(coords) <= min_points_to_simplify:
        return coords

    pts = [(float(p[0]), float(p[1])) for p in coords if isinstance(p, (list, tuple)) and len(p) >= 2]
    n = len(pts)
    if n <= min_points_to_simplify:
        return coords

    tol_sq = tolerance_deg * tolerance_deg
    keep = [False] * n
    keep[0] = True
    keep[n - 1] = True
    stack = [(0, n - 1)]

    while stack:
        start_idx, end_idx = stack.pop()
        if end_idx - start_idx <= 1:
            continue

        ax, ay = pts[start_idx]
        bx, by = pts[end_idx]
        dx = bx - ax
        dy = by - ay
        seg_len_sq = dx * dx + dy * dy

        max_dist_sq = -1.0
        farthest_idx = -1
        for i in range(start_idx + 1, end_idx):
            px, py = pts[i]
            if seg_len_sq == 0.0:
                dist_sq = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
                proj_x = ax + t * dx
                proj_y = ay + t * dy
                dist_sq = (px - proj_x) ** 2 + (py - proj_y) ** 2

            if dist_sq > max_dist_sq:
                max_dist_sq = dist_sq
                farthest_idx = i

        if max_dist_sq > tol_sq and farthest_idx != -1:
            keep[farthest_idx] = True
            stack.append((start_idx, farthest_idx))
            stack.append((farthest_idx, end_idx))

    return [
        [round(pts[i][0], 5), round(pts[i][1], 5)]
        for i in range(n)
        if keep[i]
    ]
