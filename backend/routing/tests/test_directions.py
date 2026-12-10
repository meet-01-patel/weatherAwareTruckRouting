import httpx
import pytest

from routing.services.directions import RouteOption, fetch_routes, trim_via_spur
from routing.services.geo import haversine_miles
from routing.services.errors import NoRouteError, UpstreamServiceError

from .conftest import (
    directions_json,
    meridian_line,
    polyline_through,
    route_json,
    run_with_client,
    waypoints_from_request,
)

LINE = meridian_line(100, points=21)
ORIGIN, DESTINATION = LINE[0], LINE[-1]
OSRM = {"host": "router.project-osrm.org", "path__startswith": "/route/v1/driving/"}
MAPBOX = {"host": "api.mapbox.com", "path__startswith": "/directions/v5/mapbox/driving/"}


def fetch():
    return run_with_client(lambda client: fetch_routes(client, ORIGIN, DESTINATION))


def three_routes():
    east = polyline_through([ORIGIN, (-99.6, 35.7), DESTINATION])
    west = polyline_through([ORIGIN, (-100.4, 35.7), DESTINATION])
    return directions_json(route_json(LINE, summary="I 35"), route_json(east), route_json(west))


def test_uses_osrm_without_token_and_parses_routes(upstream):
    route = upstream.get(**OSRM).mock(return_value=httpx.Response(200, json=three_routes()))
    routes = fetch()

    assert len(routes) == 3
    assert {r.provider for r in routes} == {"osrm"}
    assert {r.source for r in routes} == {"alternative"}
    assert routes[0].summary == "I 35"
    assert len(routes[0].segment_durations) == len(routes[0].coords) - 1
    assert route.calls.last.request.url.params["alternatives"] == "3"


def test_uses_mapbox_when_token_is_set(settings, upstream):
    settings.MAPBOX_TOKEN = "pk.test-token"
    route = upstream.get(**MAPBOX).mock(return_value=httpx.Response(200, json=three_routes()))
    routes = fetch()

    assert {r.provider for r in routes} == {"mapbox"}
    params = route.calls.last.request.url.params
    assert params["alternatives"] == "true"
    assert params["access_token"] == "pk.test-token"
    assert params["annotations"] == "duration,distance"


def test_falls_back_to_osrm_when_mapbox_fails(settings, upstream):
    settings.MAPBOX_TOKEN = "pk.bad"
    upstream.get(**MAPBOX).mock(return_value=httpx.Response(401, json={"message": "Not Authorized"}))
    upstream.get(**OSRM).mock(return_value=httpx.Response(200, json=three_routes()))
    assert {r.provider for r in fetch()} == {"osrm"}


def test_no_route_raises(upstream):
    upstream.get(**OSRM).mock(return_value=httpx.Response(400, json={"code": "NoRoute", "message": "Impossible"}))
    with pytest.raises(NoRouteError):
        fetch()


def test_server_errors_are_retried_then_reported(upstream):
    route = upstream.get(**OSRM).mock(return_value=httpx.Response(503))
    with pytest.raises(UpstreamServiceError):
        fetch()
    assert route.call_count == 2


def _via_handler(make_route):
    """Primary request → one straight route; via requests → ``make_route(waypoints)``."""

    def handler(request):
        waypoints = waypoints_from_request(request)
        if len(waypoints) == 2:
            return httpx.Response(200, json=directions_json(route_json(LINE)))
        return httpx.Response(200, json=directions_json(make_route(waypoints)))

    return handler


def test_detours_fill_in_missing_alternatives(upstream):
    upstream.get(**OSRM).mock(side_effect=_via_handler(lambda wps: route_json(polyline_through(wps))))
    routes = fetch()

    assert [r.source for r in routes] == ["alternative", "detour", "detour"]
    # One detour bends east of the straight route, the other west.
    mid_lons = sorted(r.coords[len(r.coords) // 2][0] for r in routes[1:])
    assert mid_lons[0] < ORIGIN[0] < mid_lons[1]


def test_detour_identical_to_existing_route_is_dropped(upstream):
    upstream.get(**OSRM).mock(side_effect=_via_handler(lambda wps: route_json(LINE)))
    assert len(fetch()) == 1


def test_overlong_detour_is_dropped(upstream):
    def loop(wps):
        far = (wps[1][0] * 1.05, wps[1][1])  # way off to the side
        return route_json(polyline_through([wps[0], far, (far[0], far[1] + 1), wps[-1]]))

    upstream.get(**OSRM).mock(side_effect=_via_handler(loop))
    assert len(fetch()) == 1


def _option(coords, mph=60.0):
    raw = route_json(coords, mph=mph)
    return RouteOption(
        coords=coords,
        distance_meters=raw["distance"],
        duration_seconds=raw["duration"],
        segment_durations=raw["legs"][0]["annotation"]["duration"],
        summary="",
        provider="osrm",
        source="detour",
    )


def test_out_and_back_spur_to_the_via_point_is_trimmed():
    junction, tip = (-100.0, 35.5), (-99.7, 35.5)  # ~17 mile spur east of the junction
    coords = polyline_through([ORIGIN, junction, tip, junction, DESTINATION], step_miles=1)
    option = _option(coords)
    trimmed = trim_via_spur(option, tip)

    spur_miles = haversine_miles(junction, tip)
    assert trimmed.distance_meters == pytest.approx(option.distance_meters - 2 * spur_miles * 1609.344, rel=0.03)
    assert trimmed.duration_seconds == pytest.approx(option.duration_seconds - 2 * spur_miles * 60, rel=0.03)
    assert len(trimmed.segment_durations) == len(trimmed.coords) - 1
    assert sum(trimmed.segment_durations) == pytest.approx(trimmed.duration_seconds, rel=1e-6)
    assert min(haversine_miles(c, tip) for c in trimmed.coords) > spur_miles - 1.5


def test_genuine_detour_without_spur_is_untouched():
    coords = polyline_through([ORIGIN, (-99.6, 35.7), DESTINATION], step_miles=1)
    option = _option(coords)
    assert trim_via_spur(option, (-99.6, 35.7)) is option
