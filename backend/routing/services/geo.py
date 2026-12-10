"""Small, dependency-free geodesy helpers. Coordinates are (lon, lat), GeoJSON order."""

import math
from collections.abc import Sequence

Coord = tuple[float, float]

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344
KM_PER_MILE = 1.609344


def haversine_miles(a: Coord, b: Coord) -> float:
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(coords: Sequence[Coord]) -> list[float]:
    total = 0.0
    result = [0.0]
    for a, b in zip(coords, coords[1:]):
        total += haversine_miles(a, b)
        result.append(total)
    return result


def interpolate(a: Coord, b: Coord, t: float) -> Coord:
    """Linear interpolation; accurate enough over the short segments of a route polyline."""
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def initial_bearing(a: Coord, b: Coord) -> float:
    """Compass bearing from a to b, in degrees [0, 360)."""
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dlon = math.radians(b[0] - a[0])
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def destination_point(start: Coord, bearing_deg: float, distance_miles: float) -> Coord:
    """Point reached travelling ``distance_miles`` from ``start`` on a great circle."""
    lon1, lat1 = math.radians(start[0]), math.radians(start[1])
    bearing = math.radians(bearing_deg)
    d = distance_miles / EARTH_RADIUS_MILES
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(bearing))
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(d) * math.cos(lat1),
        math.cos(d) - math.sin(lat1) * math.sin(lat2),
    )
    lon = (math.degrees(lon2) + 540) % 360 - 180
    return (lon, math.degrees(lat2))


def simplify(coords: Sequence[Coord], tolerance_deg: float) -> list[Coord]:
    """Ramer–Douglas–Peucker simplification (iterative, planar in degrees).

    Used only to shrink geometry sent to the map; sampling uses the full line.
    """
    n = len(coords)
    if n < 3:
        return list(coords)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        start, end = stack.pop()
        max_dist, index = 0.0, -1
        for i in range(start + 1, end):
            dist = _perpendicular_distance(coords[i], coords[start], coords[end])
            if dist > max_dist:
                max_dist, index = dist, i
        if index != -1 and max_dist > tolerance_deg:
            keep[index] = True
            stack.append((start, index))
            stack.append((index, end))
    return [c for c, k in zip(coords, keep) if k]


def _perpendicular_distance(p: Coord, a: Coord, b: Coord) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dy == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def round_coord(coord: Coord, ndigits: int = 5) -> list[float]:
    return [round(coord[0], ndigits), round(coord[1], ndigits)]
