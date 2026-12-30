"""
Geospatial route-corridor matching for U.S. fuel stations.

Important limitation:
    Corridor proximity measures straight-line geodesic distance from each
    station's coordinates to the nearest point on the route polyline, NOT
    actual driving detour distance along local roads or highway ramps.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from apps.stations.models import FuelStation

EARTH_RADIUS_METERS = 6371008.8
METERS_PER_MILE = 1609.344
MILES_PER_LAT_DEGREE_MIN = 68.7
MILES_PER_LON_DEGREE_EQUATOR = 69.172
GRID_CELL_DEGREES = 0.25


def haversine_miles(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Compute great-circle geodesic distance in statute miles between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return (EARTH_RADIUS_METERS * c) / METERS_PER_MILE


@dataclass(frozen=True)
class MatchedFuelStation:
    id: int
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    retail_price: float
    coordinates: tuple[float, float]  # [longitude, latitude]
    distance_from_route_miles: float
    mile_marker: float

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'opis_id': self.opis_id,
            'name': self.name,
            'address': self.address,
            'city': self.city,
            'state': self.state,
            'retail_price': self.retail_price,
            'coordinates': [self.coordinates[0], self.coordinates[1]],
            'distance_from_route_miles': self.distance_from_route_miles,
            'mile_marker': self.mile_marker,
        }


@dataclass(frozen=True)
class _RouteSegment:
    lon1: float
    lat1: float
    lon2: float
    lat2: float
    length_miles: float
    cum_start_miles: float
    cos_ref: float
    bx: float
    by: float
    ab_sq: float
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float


def _is_valid_coord(lon: float, lat: float) -> bool:
    return (
        math.isfinite(lon)
        and math.isfinite(lat)
        and -180.0 <= lon <= 180.0
        and -90.0 <= lat <= 90.0
    )


def _lon_padding_degrees(corridor_miles: float, lat_a: float, lat_b: float) -> float:
    max_abs_lat = min(max(abs(lat_a), abs(lat_b)), 89.0)
    cos_lat = max(math.cos(math.radians(max_abs_lat)), 0.05)
    return (corridor_miles / (MILES_PER_LON_DEGREE_EQUATOR * cos_lat)) + 1e-4


def _build_segments(coords: list, corridor_miles: float) -> list[_RouteSegment]:
    lat_pad = (corridor_miles / MILES_PER_LAT_DEGREE_MIN) + 1e-4
    segments: list[_RouteSegment] = []
    running_miles = 0.0

    for idx in range(len(coords) - 1):
        p1 = coords[idx]
        p2 = coords[idx + 1]
        if not (isinstance(p1, (list, tuple)) and isinstance(p2, (list, tuple))):
            continue
        if len(p1) < 2 or len(p2) < 2:
            continue

        lon1, lat1 = float(p1[0]), float(p1[1])
        lon2, lat2 = float(p2[0]), float(p2[1])
        if not (_is_valid_coord(lon1, lat1) and _is_valid_coord(lon2, lat2)):
            continue

        seg_len_miles = haversine_miles(lon1, lat1, lon2, lat2)
        ref_lat_rad = math.radians((lat1 + lat2) / 2.0)
        cos_ref = max(math.cos(ref_lat_rad), 0.05)
        bx = math.radians(lon2 - lon1) * EARTH_RADIUS_METERS * cos_ref
        by = math.radians(lat2 - lat1) * EARTH_RADIUS_METERS
        ab_sq = bx * bx + by * by
        lon_pad = _lon_padding_degrees(corridor_miles, lat1, lat2)

        segments.append(
            _RouteSegment(
                lon1=lon1,
                lat1=lat1,
                lon2=lon2,
                lat2=lat2,
                length_miles=seg_len_miles,
                cum_start_miles=running_miles,
                cos_ref=cos_ref,
                bx=bx,
                by=by,
                ab_sq=ab_sq,
                min_lat=min(lat1, lat2) - lat_pad,
                max_lat=max(lat1, lat2) + lat_pad,
                min_lon=min(lon1, lon2) - lon_pad,
                max_lon=max(lon1, lon2) + lon_pad,
            )
        )
        running_miles += seg_len_miles

    return segments


def _build_segment_grid(
    segments: list[_RouteSegment],
    cell_size: float = GRID_CELL_DEGREES,
) -> dict[tuple[int, int], list[_RouteSegment]]:
    """Index segments by padded 2D grid cells so each station checks O(1) nearby segments."""
    grid: dict[tuple[int, int], list[_RouteSegment]] = defaultdict(list)
    for seg in segments:
        r_start = math.floor(seg.min_lat / cell_size)
        r_end = math.floor(seg.max_lat / cell_size)
        c_start = math.floor(seg.min_lon / cell_size)
        c_end = math.floor(seg.max_lon / cell_size)
        for r in range(r_start, r_end + 1):
            for c in range(c_start, c_end + 1):
                grid[(r, c)].append(seg)
    return grid


def find_stations_along_route(
    geometry: dict,
    corridor_miles: float | None = None,
) -> list[MatchedFuelStation]:
    """
    Find geocoded fuel stations within ``corridor_miles`` of a GeoJSON
    ``LineString`` route, ordered by approximate mile marker along the route.

    Uses PostgreSQL's ``(latitude, longitude)`` index for bounding-box
    pre-filtering, then a 2D spatial grid index + tangent-plane projection and
    Haversine distance for fast geodesic matching.
    """
    if corridor_miles is None:
        corridor_miles = float(getattr(settings, 'DEFAULT_CORRIDOR_MILES', 5.0))
    else:
        corridor_miles = float(corridor_miles)

    if corridor_miles <= 0:
        raise ValueError('corridor_miles must be greater than 0.')

    if not isinstance(geometry, dict) or geometry.get('type') != 'LineString':
        raise ValueError('Route geometry must be a GeoJSON LineString.')

    coords = geometry.get('coordinates') or []
    if not isinstance(coords, list) or not coords:
        return []

    valid_coords = [
        (float(pt[0]), float(pt[1]))
        for pt in coords
        if isinstance(pt, (list, tuple))
        and len(pt) >= 2
        and _is_valid_coord(float(pt[0]), float(pt[1]))
    ]
    if not valid_coords:
        return []

    lons = [pt[0] for pt in valid_coords]
    lats = [pt[1] for pt in valid_coords]
    min_lon, max_lon = min(lons), max(lons)
    min_lat, max_lat = min(lats), max(lats)

    lat_pad = (corridor_miles / MILES_PER_LAT_DEGREE_MIN) + 1e-4
    lon_pad = _lon_padding_degrees(corridor_miles, min_lat, max_lat)

    q_min_lat = max(-90.0, min_lat - lat_pad)
    q_max_lat = min(90.0, max_lat + lat_pad)
    q_min_lon = max(-180.0, min_lon - lon_pad)
    q_max_lon = min(180.0, max_lon + lon_pad)

    candidates = (
        FuelStation.objects.filter(
            latitude__isnull=False,
            longitude__isnull=False,
            latitude__gte=Decimal(f'{q_min_lat:.6f}'),
            latitude__lte=Decimal(f'{q_max_lat:.6f}'),
            longitude__gte=Decimal(f'{q_min_lon:.6f}'),
            longitude__lte=Decimal(f'{q_max_lon:.6f}'),
        )
        .only(
            'id',
            'opis_id',
            'name',
            'address',
            'city',
            'state',
            'retail_price',
            'latitude',
            'longitude',
        )
        .iterator(chunk_size=1000)
    )

    segments = _build_segments(valid_coords, corridor_miles)
    segment_grid = _build_segment_grid(segments) if segments else {}
    single_point = valid_coords[0] if not segments else None

    matched: list[MatchedFuelStation] = []
    for station in candidates:
        if station.latitude is None or station.longitude is None:
            continue
        s_lat = float(station.latitude)
        s_lon = float(station.longitude)
        if not _is_valid_coord(s_lon, s_lat):
            continue

        if single_point is not None:
            best_dist = haversine_miles(s_lon, s_lat, single_point[0], single_point[1])
            best_mile = 0.0
        else:
            best_dist = math.inf
            best_mile = 0.0
            cell = (
                math.floor(s_lat / GRID_CELL_DEGREES),
                math.floor(s_lon / GRID_CELL_DEGREES),
            )
            nearby_segments = segment_grid.get(cell)
            if not nearby_segments:
                continue

            for seg in nearby_segments:
                if not (
                    seg.min_lat <= s_lat <= seg.max_lat
                    and seg.min_lon <= s_lon <= seg.max_lon
                ):
                    continue

                if seg.ab_sq == 0.0:
                    t = 0.0
                else:
                    px = math.radians(s_lon - seg.lon1) * EARTH_RADIUS_METERS * seg.cos_ref
                    py = math.radians(s_lat - seg.lat1) * EARTH_RADIUS_METERS
                    t = max(0.0, min(1.0, (px * seg.bx + py * seg.by) / seg.ab_sq))

                c_lon = seg.lon1 + t * (seg.lon2 - seg.lon1)
                c_lat = seg.lat1 + t * (seg.lat2 - seg.lat1)
                dist_miles = haversine_miles(s_lon, s_lat, c_lon, c_lat)

                if dist_miles < best_dist:
                    best_dist = dist_miles
                    best_mile = seg.cum_start_miles + t * seg.length_miles

        if best_dist <= corridor_miles:
            matched.append(
                MatchedFuelStation(
                    id=station.id,
                    opis_id=station.opis_id,
                    name=station.name,
                    address=station.address,
                    city=station.city,
                    state=station.state,
                    retail_price=round(float(station.retail_price), 4),
                    coordinates=(round(s_lon, 6), round(s_lat, 6)),
                    distance_from_route_miles=round(best_dist, 2),
                    mile_marker=round(best_mile, 2),
                )
            )

    matched.sort(
        key=lambda item: (
            item.mile_marker,
            item.distance_from_route_miles,
            item.retail_price,
            item.id,
        )
    )
    return matched
