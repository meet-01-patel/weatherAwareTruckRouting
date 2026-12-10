"""End-to-end API tests with every third-party service mocked."""

from datetime import timedelta

import httpx
import pytest

from routing.services.weather import iso_utc

from .conftest import (
    directions_json,
    future_departure,
    meridian_line,
    mock_open_meteo,
    polyline_through,
    route_json,
    waypoints_from_request,
)

CHICAGO = (-87.63, 41.88)
DENVER = (-104.99, 39.74)
PLACES = {"chicago, il": CHICAGO, "denver, co": DENVER}
OSRM = {"host": "router.project-osrm.org", "path__startswith": "/route/v1/driving/"}
PHOTON = {"host": "photon.komoot.io", "path": "/api/"}
STORM_LAT = 42.3  # a wind storm north of the direct Chicago → Denver line


def analyze_payload(**overrides):
    return {
        "origin": "Chicago, IL",
        "destination": "Denver, CO",
        "departure_time": iso_utc(future_departure()),
        "load_weight_lbs": 45_000,
        "sample_interval_miles": 25,
        **overrides,
    }


def photon_handler(request):
    query = request.url.params["q"].lower()
    features = []
    if query in PLACES:
        lon, lat = PLACES[query]
        name, state = request.url.params["q"].split(", ")
        features.append(
            {"geometry": {"coordinates": [lon, lat]}, "properties": {"name": name, "state": state, "country": "USA"}}
        )
    return httpx.Response(200, json={"type": "FeatureCollection", "features": features})


def three_routes_handler(request):
    """Direct route, a northern route through the storm, and a longer southern route."""
    origin, destination = waypoints_from_request(request)
    mid = ((origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2)
    direct = polyline_through([origin, destination])
    north = polyline_through([origin, (mid[0], mid[1] + 2.2), destination])
    south = polyline_through([origin, (mid[0], mid[1] - 2.5), destination])
    return httpx.Response(
        200,
        json=directions_json(route_json(direct, summary="I 80"), route_json(north, summary="I 90"), route_json(south)),
    )


def storm(lat, lon, when):
    return {"wind": 50.0, "gust": 65.0} if lat >= STORM_LAT else {}


@pytest.fixture
def mocked_services(upstream):
    upstream.get(**PHOTON).mock(side_effect=photon_handler)
    upstream.get(**OSRM).mock(side_effect=three_routes_handler)
    mock_open_meteo(upstream, conditions=storm)
    return upstream


def test_root_redirects_to_api_index(client):
    response = client.get("/")
    assert response.status_code == 302 and response["Location"] == "/api/"
    body = client.get("/api/").json()
    assert body["endpoints"]["analyze"] == "POST /api/routes/analyze/"


def test_health(client):
    response = client.get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "routing_provider": "osrm", "weather_provider": "open-meteo"}


def test_analyze_ranks_three_routes(client, mocked_services):
    response = client.post("/api/routes/analyze/", analyze_payload(), content_type="application/json")
    assert response.status_code == 200, response.content
    body = response.json()

    assert body["origin"]["label"] == "Chicago, IL, USA"
    assert body["routing_provider"] == "osrm"
    routes = body["routes"]
    assert [r["rank"] for r in routes] == [1, 2, 3]
    assert [r["recommended"] for r in routes] == [True, False, False]

    # Direct route is calm and shortest; the northern route crosses 50 mph winds,
    # which with a 45,000 lb load is No Travel, so it ranks last.
    assert [r["id"] for r in routes] == ["route-a", "route-c", "route-b"]
    assert routes[0]["via"] == "I 80"
    assert routes[0]["summary"]["severe_miles"] == 0
    # The reason compares the winner with the runner-up: both calm, so time decides.
    assert routes[0]["ranking_reason"].startswith("Same weather risk; shortest travel time")
    assert routes[1]["ranking_reason"] is None
    assert routes[2]["summary"]["no_travel_miles"] > 0
    assert routes[2]["summary"]["max_risk_label"] == "No Travel"

    for route in routes:
        checkpoints = route["checkpoints"]
        summary = route["summary"]
        assert checkpoints[0]["distance_miles"] == 0
        assert checkpoints[-1]["distance_miles"] == summary["distance_miles"]
        assert sum(cp["segment_miles"] for cp in checkpoints) == pytest.approx(summary["distance_miles"], abs=0.1)
        assert sum(summary["risk_breakdown"].values()) == pytest.approx(summary["distance_miles"], abs=0.3)
        assert [cp["eta"] for cp in checkpoints] == sorted(cp["eta"] for cp in checkpoints)
        assert checkpoints[-1]["eta"] == summary["arrival_time"]
        assert len(route["risk_segments"]["features"]) == len(checkpoints)
        assert route["geometry"]["type"] == "LineString"
        assert len(route["corridor"]) > 10

    stormy = [cp for cp in routes[2]["checkpoints"] if cp["risk"]["label"] == "No Travel"]
    assert stormy and all(cp["lat"] >= STORM_LAT - 0.05 for cp in stormy)
    assert stormy[0]["weather"]["wind_mph"] == 50.0
    assert stormy[0]["risk"]["factors"]["load_override"] == 5


def test_lighter_load_softens_the_storm(client, mocked_services):
    response = client.post(
        "/api/routes/analyze/", analyze_payload(load_weight_lbs=20_000), content_type="application/json"
    )
    northern = next(r for r in response.json()["routes"] if r["id"] == "route-b")
    assert northern["summary"]["no_travel_miles"] == 0
    assert northern["summary"]["severe_miles"] > 0


def test_analyze_accepts_coordinates_without_geocoding(client, upstream):
    upstream.get(**OSRM).mock(side_effect=three_routes_handler)
    mock_open_meteo(upstream)
    payload = analyze_payload(
        origin={"label": "Chicago", "lat": CHICAGO[1], "lon": CHICAGO[0]},
        destination={"lat": DENVER[1], "lon": DENVER[0]},
        sample_interval_miles=50,
    )
    response = client.post("/api/routes/analyze/", payload, content_type="application/json")
    assert response.status_code == 200, response.content
    assert response.json()["origin"]["label"] == "Chicago"
    assert response.json()["destination"]["label"] == "39.7400, -104.9900"


@pytest.mark.parametrize(
    "overrides, field",
    [
        ({"sample_interval_miles": 30}, "sample_interval_miles"),
        ({"load_weight_lbs": -1}, "load_weight_lbs"),
        ({"departure_time": iso_utc(future_departure(hours=-3))}, "departure_time"),
        ({"departure_time": iso_utc(future_departure() + timedelta(days=12))}, "departure_time"),
        ({"origin": ""}, "origin"),
        ({"destination": {"lat": 120, "lon": 0}}, "destination"),
    ],
)
def test_analyze_validation_errors(client, overrides, field):
    response = client.post("/api/routes/analyze/", analyze_payload(**overrides), content_type="application/json")
    assert response.status_code == 400
    assert field in response.json()


def test_unknown_location_is_a_400(client, upstream):
    upstream.get(**PHOTON).mock(side_effect=photon_handler)
    response = client.post(
        "/api/routes/analyze/", analyze_payload(origin="Atlantis"), content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "location_not_found"
    assert "Atlantis" in response.json()["detail"]


def test_no_route_is_a_422(client, upstream):
    upstream.get(**PHOTON).mock(side_effect=photon_handler)
    upstream.get(**OSRM).mock(return_value=httpx.Response(400, json={"code": "NoRoute"}))
    response = client.post("/api/routes/analyze/", analyze_payload(), content_type="application/json")
    assert response.status_code == 422
    assert response.json()["code"] == "no_route"


def test_upstream_outage_is_a_502(client, upstream):
    upstream.get(**PHOTON).mock(side_effect=photon_handler)
    upstream.get(**OSRM).mock(side_effect=three_routes_handler)
    upstream.get(host="api.open-meteo.com").mock(return_value=httpx.Response(503))
    response = client.post("/api/routes/analyze/", analyze_payload(), content_type="application/json")
    assert response.status_code == 502
    assert response.json()["code"] == "upstream_error"
    assert "Open-Meteo" in response.json()["detail"]


def test_corridor_heatmap(client, upstream):
    mock_open_meteo(upstream, conditions=storm)
    payload = {
        "corridors": [[list(c) for c in meridian_line(150, start=(-95.0, 41.0), points=31)]],
        "departure_time": iso_utc(future_departure()),
        "load_weight_lbs": 45_000,
    }
    response = client.post("/api/weather/corridor-heatmap/", payload, content_type="application/json")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["hours"] == 48
    assert len(body["hour_times"]) == len(body["intensity"]) == len(body["peak_level"]) == 49
    assert all(len(frame) == len(body["points"]) for frame in body["intensity"])
    assert set(body["peak_level"]) == {5}  # the storm sits on the northern half for all 48 h


def test_corridor_heatmap_with_bbox(client, upstream):
    mock_open_meteo(upstream)
    payload = {"bbox": [-101, 35, -99, 36], "departure_time": iso_utc(future_departure()), "hours": 12}
    response = client.post("/api/weather/corridor-heatmap/", payload, content_type="application/json")
    assert response.status_code == 200, response.content
    assert len(response.json()["intensity"]) == 13


@pytest.mark.parametrize(
    "payload",
    [
        {},  # neither corridors nor bbox
        {"corridors": [[[-100, 35], [-100, 36]]], "bbox": [-101, 35, -99, 36]},  # both
        {"corridors": [[[-100, 35]]]},  # a line needs two points
        {"bbox": [-99, 35, -101, 36]},  # inverted
    ],
)
def test_corridor_heatmap_validation(client, payload):
    payload = {"departure_time": iso_utc(future_departure()), **payload}
    response = client.post("/api/weather/corridor-heatmap/", payload, content_type="application/json")
    assert response.status_code == 400


def test_autocomplete(client, upstream):
    route = upstream.get(**PHOTON).mock(side_effect=photon_handler)
    assert client.get("/api/geocode/autocomplete/?q=ch").json() == {"results": []}
    assert route.call_count == 0

    results = client.get("/api/geocode/autocomplete/?q=Chicago, IL").json()["results"]
    assert results == [{"label": "Chicago, IL, USA", "lat": 41.88, "lon": -87.63}]
