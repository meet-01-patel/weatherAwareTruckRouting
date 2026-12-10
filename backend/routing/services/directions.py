"""Up to three distinct driving routes between two points (Mapbox, or OSRM as fallback).

When the provider returns fewer than three alternatives, extra candidates are
requested through via points offset to either side of the main route. A
candidate is kept only if it is genuinely different from the routes already
found and not an absurd detour.
"""

import asyncio
import logging
from dataclasses import dataclass, replace

import httpx
from django.conf import settings

from .errors import NoRouteError, UpstreamServiceError
from .geo import KM_PER_MILE, METERS_PER_MILE, Coord, destination_point, haversine_miles, initial_bearing
from .http import get_json, use_mapbox
from .sampler import RouteProfile, build_profile

logger = logging.getLogger(__name__)

MAX_ROUTES = 3
DETOUR_OFFSET_FRACTION = 0.10  # of the straight-line trip distance
DETOUR_MIN_OFFSET_MILES = 15 / KM_PER_MILE
DETOUR_MAX_OFFSET_MILES = 120 / KM_PER_MILE
DETOUR_MAX_LENGTH_RATIO = 1.4  # vs the primary route
DUPLICATE_OVERLAP_FRACTION = 0.85
_OVERLAP_CELL_DEG = 0.01  # ~1 km neighbourhood when checking route overlap
SPUR_TOLERANCE_MILES = 0.12  # outbound and return within ~200 m = the same road
SPUR_TIP_SLACK_MILES = 0.5  # ignore the U-turn manoeuvre right at the via point
_SPUR_CELL_DEG = 0.004


@dataclass(frozen=True)
class RouteOption:
    coords: list[Coord]
    distance_meters: float
    duration_seconds: float
    segment_durations: list[float] | None
    summary: str  # e.g. "I 80, I 76" (Mapbox); often empty from OSRM
    provider: str  # "mapbox" | "osrm"
    source: str  # "alternative" | "detour"


async def fetch_routes(client: httpx.AsyncClient, origin: Coord, destination: Coord) -> list[RouteOption]:
    """Primary route first, then alternatives in provider order, then detours."""
    provider = "mapbox" if use_mapbox() else "osrm"
    try:
        routes = await _request_routes(client, provider, [origin, destination], alternatives=True)
    except UpstreamServiceError as exc:
        if provider != "mapbox":
            raise
        logger.warning("Mapbox directions failed (%s); falling back to OSRM", exc.message)
        provider = "osrm"
        routes = await _request_routes(client, provider, [origin, destination], alternatives=True)

    if not routes:
        raise NoRouteError("No drivable route was found between the origin and destination.")
    routes = routes[:MAX_ROUTES]
    if len(routes) < MAX_ROUTES:
        routes += await _detour_routes(client, provider, origin, destination, routes, MAX_ROUTES - len(routes))
    return routes


async def _detour_routes(
    client: httpx.AsyncClient,
    provider: str,
    origin: Coord,
    destination: Coord,
    existing: list[RouteOption],
    needed: int,
) -> list[RouteOption]:
    primary = existing[0]
    profile = build_profile(primary.coords, distance_meters=primary.distance_meters)
    midpoint = profile.point_at(profile.distance_miles / 2)
    bearing = initial_bearing(origin, destination)
    offset = min(
        max(haversine_miles(origin, destination) * DETOUR_OFFSET_FRACTION, DETOUR_MIN_OFFSET_MILES),
        DETOUR_MAX_OFFSET_MILES,
    )
    vias = [destination_point(midpoint, bearing + side, offset) for side in (90, -90)]
    results = await asyncio.gather(
        *(_request_routes(client, provider, [origin, via, destination], alternatives=False) for via in vias),
        return_exceptions=True,
    )

    found: list[RouteOption] = []
    for via, result in zip(vias, results):
        if isinstance(result, BaseException):
            logger.info("Detour request failed: %s", result)
            continue
        if not result:
            continue
        candidate = trim_via_spur(replace(result[0], source="detour"), via)
        if candidate.distance_meters > primary.distance_meters * DETOUR_MAX_LENGTH_RATIO:
            continue
        if any(_overlap_fraction(candidate, other) > DUPLICATE_OVERLAP_FRACTION for other in existing + found):
            continue
        found.append(candidate)
        if len(found) == needed:
            break
    return found


def _overlap_fraction(candidate: RouteOption, other: RouteOption) -> float:
    """Share of the candidate's length lying within ~1 km of ``other``."""
    other_profile = build_profile(other.coords, distance_meters=other.distance_meters)
    cells = {_cell(c) for c in other_profile.resample(0.25)}
    samples = build_profile(candidate.coords, distance_meters=candidate.distance_meters).resample(2.0)
    return sum(_is_near(c, cells) for c in samples) / len(samples)


def _cell(c: Coord) -> tuple[int, int]:
    return (round(c[0] / _OVERLAP_CELL_DEG), round(c[1] / _OVERLAP_CELL_DEG))


def _is_near(c: Coord, cells: set[tuple[int, int]]) -> bool:
    cx, cy = _cell(c)
    return any((cx + dx, cy + dy) in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1))


async def _request_routes(
    client: httpx.AsyncClient, provider: str, waypoints: list[Coord], *, alternatives: bool
) -> list[RouteOption]:
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in waypoints)
    params = {"geometries": "geojson", "overview": "full", "annotations": "duration,distance", "steps": "false"}
    if provider == "mapbox":
        url = f"{settings.MAPBOX_BASE_URL}/directions/v5/mapbox/driving/{path}"
        params |= {"alternatives": "true" if alternatives else "false", "access_token": settings.MAPBOX_TOKEN}
        service = "Mapbox Directions"
    else:
        url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}"
        params |= {"alternatives": "3" if alternatives else "false"}
        service = "OSRM routing"

    data = await get_json(client, url, params=params, service=service, error_json_statuses=frozenset({400, 404, 422}))
    if not isinstance(data, dict):
        raise UpstreamServiceError(service, "returned an unexpected response")
    code = data.get("code")
    if code in {"NoRoute", "NoSegment"}:
        raise NoRouteError("No drivable route was found between the origin and destination.")
    if code != "Ok":
        raise UpstreamServiceError(service, str(data.get("message") or code or "unexpected response"))
    try:
        return [r for r in (_parse_route(raw, provider) for raw in data.get("routes") or []) if r]
    except (KeyError, TypeError, ValueError) as exc:
        raise UpstreamServiceError(service, "returned a malformed route") from exc


def _parse_route(raw: dict, provider: str) -> RouteOption | None:
    coords = [(float(c[0]), float(c[1])) for c in raw["geometry"]["coordinates"]]
    if len(coords) < 2:
        return None

    durations: list[float] | None = []
    summaries: list[str] = []
    for leg in raw.get("legs") or []:
        leg_durations = (leg.get("annotation") or {}).get("duration")
        if leg_durations is None or durations is None:
            durations = None
        else:
            durations.extend(float(d) for d in leg_durations)
        for part in (leg.get("summary") or "").split(","):
            part = part.strip()
            if part and part not in summaries:
                summaries.append(part)
    if durations is not None and len(durations) != len(coords) - 1:
        durations = None

    return RouteOption(
        coords=coords,
        distance_meters=float(raw["distance"]),
        duration_seconds=float(raw["duration"]),
        segment_durations=durations,
        summary=", ".join(summaries),
        provider=provider,
        source="alternative",
    )


def trim_via_spur(option: RouteOption, via: Coord) -> RouteOption:
    """Remove the out-and-back spur a forced via point often creates.

    When the via point lies off the natural road, the router drives up to it
    and straight back the same way. Starting near the via point, walk back along
    the outbound path while it still runs alongside the return path. Then cut
    from where the two paths meet to where they part, and subtract that
    distance and time.
    """
    profile = build_profile(
        option.coords,
        distance_meters=option.distance_meters,
        duration_seconds=option.duration_seconds,
        segment_durations=option.segment_durations,
    )
    tip_index = min(range(len(profile.coords)), key=lambda i: haversine_miles(profile.coords[i], via))
    tip = profile.cum_miles[tip_index]

    # Index the return path (after the tip) for fast "is this point on it?" lookups.
    cells: dict[tuple[int, int], list[tuple[float, Coord]]] = {}
    miles = tip
    while miles <= profile.distance_miles:
        point = profile.point_at(miles)
        cells.setdefault(_spur_cell(point), []).append((miles, point))
        miles += 0.05

    def on_return_path(point: Coord) -> float | None:
        cx, cy = _spur_cell(point)
        best: tuple[float, float] | None = None  # (distance to point, miles along route)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for m, candidate in cells.get((cx + dx, cy + dy), ()):
                    d = haversine_miles(point, candidate)
                    if d <= SPUR_TOLERANCE_MILES and (best is None or d < best[0]):
                        best = (d, m)
        return None if best is None else best[1]

    cut: tuple[float, float] | None = None
    back = SPUR_TIP_SLACK_MILES
    while tip - back > 0:
        rejoin = on_return_path(profile.point_at(tip - back))
        if rejoin is None:
            break
        cut = (tip - back, rejoin)
        back += 0.25
    if cut is None or cut[1] - cut[0] < 2 * SPUR_TIP_SLACK_MILES:
        return option
    return _cut_route(option, profile, *cut)


def _spur_cell(c: Coord) -> tuple[int, int]:
    return (int(c[0] // _SPUR_CELL_DEG), int(c[1] // _SPUR_CELL_DEG))


def _cut_route(option: RouteOption, profile: RouteProfile, start: float, end: float) -> RouteOption:
    """Drop the stretch between ``start`` and ``end`` miles; the two ends are the same place on the road."""
    removed_seconds = profile.seconds_at(end) - profile.seconds_at(start)
    kept = (
        [(m, c) for m, c in zip(profile.cum_miles, profile.coords) if m < start]
        + [(start, profile.point_at(start)), (end, profile.point_at(end))]
        + [(m, c) for m, c in zip(profile.cum_miles, profile.coords) if m > end]
    )
    seconds = [profile.seconds_at(m) - (removed_seconds if m >= end else 0.0) for m, _ in kept]
    return replace(
        option,
        coords=[c for _, c in kept],
        distance_meters=option.distance_meters - (end - start) * METERS_PER_MILE,
        duration_seconds=option.duration_seconds - removed_seconds,
        segment_durations=[max(b - a, 0.0) for a, b in zip(seconds, seconds[1:])],
    )
