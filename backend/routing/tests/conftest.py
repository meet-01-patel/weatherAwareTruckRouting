"""Shared fixtures and synthetic payload builders. Tests never touch the network."""

import asyncio
import math
from datetime import UTC, date, datetime, time, timedelta

import httpx
import pytest
import respx
from django.core.cache import cache

from routing.services.geo import METERS_PER_MILE, Coord, cumulative_miles, haversine_miles
from routing.services.http import async_client

MILES_PER_DEG_LAT = 2 * math.pi * 3958.7613 / 360


@pytest.fixture(autouse=True)
def isolated_settings(settings):
    cache.clear()
    settings.MAPBOX_TOKEN = ""
    settings.ROUTING_PROVIDER = "auto"
    settings.HTTP_RETRY_BACKOFF_SECONDS = 0
    yield settings
    cache.clear()


@pytest.fixture
def upstream():
    """respx router: any request that is not explicitly mocked fails the test."""
    with respx.mock(assert_all_called=False) as router:
        yield router


def run_with_client(fn):
    """Run ``fn(client)`` (a coroutine function) on a fresh event loop."""

    async def main():
        async with async_client() as client:
            return await fn(client)

    return asyncio.run(main())


def future_departure(hours: int = 2) -> datetime:
    return (datetime.now(UTC) + timedelta(hours=hours)).replace(minute=0, second=0, microsecond=0)


# --------------------------------------------------------------------------- #
# Geometry builders
# --------------------------------------------------------------------------- #


def meridian_line(miles: float, start: Coord = (-100.0, 35.0), points: int | None = None) -> list[Coord]:
    """A straight line due north, so distances are exact: 1° of latitude ≈ 69.09 mi."""
    n = points or max(2, int(miles) + 1)
    span = miles / MILES_PER_DEG_LAT
    return [(start[0], start[1] + span * i / (n - 1)) for i in range(n)]


def polyline_through(waypoints: list[Coord], step_miles: float = 5.0) -> list[Coord]:
    """Densify straight legs between waypoints."""
    coords: list[Coord] = [waypoints[0]]
    for a, b in zip(waypoints, waypoints[1:]):
        steps = max(1, math.ceil(haversine_miles(a, b) / step_miles))
        coords += [(a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps) for k in range(1, steps + 1)]
    return coords


# --------------------------------------------------------------------------- #
# Directions (Mapbox / OSRM share this response shape)
# --------------------------------------------------------------------------- #


def route_json(coords: list[Coord], *, mph: float = 60.0, summary: str = "", durations: list[float] | None = None) -> dict:
    miles = cumulative_miles(coords)
    if durations is None:
        durations = [(b - a) / mph * 3600 for a, b in zip(miles, miles[1:])]
    return {
        "geometry": {"type": "LineString", "coordinates": [list(c) for c in coords]},
        "distance": miles[-1] * METERS_PER_MILE,
        "duration": sum(durations),
        "legs": [{"summary": summary, "annotation": {"duration": durations}}],
    }


def directions_json(*routes: dict) -> dict:
    return {"code": "Ok", "routes": list(routes), "waypoints": []}


def waypoints_from_request(request: httpx.Request) -> list[Coord]:
    path = request.url.path.rsplit("/", 1)[-1]
    return [tuple(float(v) for v in pair.split(",")) for pair in path.split(";")]


# --------------------------------------------------------------------------- #
# Open-Meteo
# --------------------------------------------------------------------------- #

DEFAULT_UNITS = {
    "time": "iso8601",
    "wind_speed_10m": "mp/h",
    "wind_gusts_10m": "mp/h",
    "rain": "inch",
    "showers": "inch",
    "snowfall": "inch",
    "temperature_2m": "°F",
}
CALM = {"wind": 5.0, "gust": 10.0, "rain": 0.0, "showers": 0.0, "snow": 0.0, "temp": 40.0}


def open_meteo_location(lat: float, lon: float, start: date, end: date, conditions=None, units=None) -> dict:
    """One location's payload. ``conditions(lat, lon, when)`` returns overrides of CALM."""
    hours = ((end - start).days + 1) * 24
    times = [datetime.combine(start, time(0), tzinfo=UTC) + timedelta(hours=h) for h in range(hours)]
    rows = [{**CALM, **(conditions(lat, lon, t) if conditions else {})} for t in times]
    return {
        "latitude": lat,
        "longitude": lon,
        "hourly_units": {**DEFAULT_UNITS, **(units or {})},
        "hourly": {
            "time": [t.strftime("%Y-%m-%dT%H:%M") for t in times],
            "wind_speed_10m": [r["wind"] for r in rows],
            "wind_gusts_10m": [r["gust"] for r in rows],
            "rain": [r["rain"] for r in rows],
            "showers": [r["showers"] for r in rows],
            "snowfall": [r["snow"] for r in rows],
            "temperature_2m": [r["temp"] for r in rows],
        },
    }


def open_meteo_responder(conditions=None, units=None):
    """respx side effect that answers any multi-location forecast request."""

    def handler(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        lats = [float(v) for v in params["latitude"].split(",")]
        lons = [float(v) for v in params["longitude"].split(",")]
        start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
        body = [open_meteo_location(la, lo, start, end, conditions, units) for la, lo in zip(lats, lons)]
        return httpx.Response(200, json=body if len(body) > 1 else body[0])

    return handler


def mock_open_meteo(router: respx.MockRouter, conditions=None, units=None) -> respx.Route:
    return router.get(host="api.open-meteo.com", path="/v1/forecast").mock(
        side_effect=open_meteo_responder(conditions, units)
    )
