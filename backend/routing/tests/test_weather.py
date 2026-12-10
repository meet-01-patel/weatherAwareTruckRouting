from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from routing.services import weather
from routing.services.errors import UpstreamServiceError

from .conftest import mock_open_meteo, open_meteo_location, run_with_client

START = date(2026, 12, 11)
END = date(2026, 12, 13)
T0 = datetime(2026, 12, 11, tzinfo=UTC)


def fetch(points, start=START, end=END):
    return run_with_client(lambda client: weather.fetch_forecasts(client, points, start, end))


def test_parse_converts_units_and_adds_showers_to_rain():
    location = open_meteo_location(
        40,
        -100,
        START,
        START,
        conditions=lambda *_: {"wind": 100.0, "gust": 120.0, "rain": 2.54, "showers": 2.54, "snow": 2.54, "temp": 0.0},
        units={"wind_speed_10m": "km/h", "wind_gusts_10m": "km/h", "rain": "mm", "showers": "mm", "snowfall": "cm", "temperature_2m": "°C"},
    )  # fmt: skip
    forecast = weather.parse_location(location)
    sample = forecast.sample(T0)
    assert sample.wind_mph == pytest.approx(62.1)
    assert sample.wind_gust_mph == pytest.approx(74.6)
    assert sample.rain_in == pytest.approx(0.2)  # 0.1 rain + 0.1 showers
    assert sample.snow_in == pytest.approx(1.0)
    assert sample.temp_f == pytest.approx(32.0)


def test_unknown_units_are_rejected():
    location = open_meteo_location(40, -100, START, START, units={"snowfall": "furlongs"})
    with pytest.raises(UpstreamServiceError):
        weather.parse_location(location)


def test_sample_uses_nearest_hour_for_wind_and_hour_bucket_for_precipitation():
    location = open_meteo_location(
        40, -100, START, START, conditions=lambda lat, lon, t: {"wind": float(t.hour), "rain": t.hour / 100}
    )
    forecast = weather.parse_location(location)

    at_2_20 = forecast.sample(T0 + timedelta(hours=2, minutes=20))
    assert at_2_20.wind_mph == 2.0  # nearest hour: 02:00
    assert at_2_20.rain_in == 0.03  # rain accumulated 02:00–03:00, reported at 03:00
    assert at_2_20.time == T0 + timedelta(hours=2)

    at_2_40 = forecast.sample(T0 + timedelta(hours=2, minutes=40))
    assert (at_2_40.wind_mph, at_2_40.rain_in) == (3.0, 0.03)

    on_the_hour = forecast.sample(T0 + timedelta(hours=3))
    assert (on_the_hour.wind_mph, on_the_hour.rain_in) == (3.0, 0.03)

    # Times outside the series clamp to its ends instead of failing.
    assert forecast.sample(T0 - timedelta(hours=5)).wind_mph == 0.0
    assert forecast.sample(T0 + timedelta(days=3)).wind_mph == 23.0


def test_fetch_snaps_dedupes_and_preserves_order(upstream):
    route = mock_open_meteo(upstream, conditions=lambda lat, lon, t: {"wind": lat})
    points = [(41.91, -87.65), (39.74, -104.99), (41.94, -87.62)]  # 1st and 3rd share a 0.1° cell
    forecasts = fetch(points)

    assert route.call_count == 1
    params = route.calls.last.request.url.params
    assert params["latitude"] == "41.9000,39.7000"
    assert params["longitude"] == "-87.6000,-105.0000"
    assert params["start_date"] == "2026-12-11" and params["end_date"] == "2026-12-13"
    assert params["wind_speed_unit"] == "mph" and params["precipitation_unit"] == "inch"
    assert [f.wind_mph[0] for f in forecasts] == [41.9, 39.7, 41.9]
    assert forecasts[0] is forecasts[2]


def test_single_location_object_response(upstream):
    mock_open_meteo(upstream)
    [forecast] = fetch([(40.0, -100.0)])
    assert len(forecast.wind_mph) == 72


def test_large_batches_are_chunked(upstream):
    route = mock_open_meteo(upstream)
    points = [(30 + i * 0.1, -100.0) for i in range(250)]
    assert len(fetch(points)) == 250
    assert sorted(len(c.request.url.params["latitude"].split(",")) for c in route.calls) == [50, 100, 100]


def test_cached_locations_skip_the_api(upstream):
    route = mock_open_meteo(upstream)
    fetch([(40.0, -100.0), (41.0, -100.0)])
    fetch([(40.0, -100.0), (41.0, -100.0)])
    assert route.call_count == 1

    fetch([(40.0, -100.0), (42.0, -100.0)])  # only the new point is requested
    assert route.call_count == 2
    assert route.calls.last.request.url.params["latitude"] == "42.0000"


def test_rate_limit_is_retried_then_reported(upstream):
    route = upstream.get(host="api.open-meteo.com").mock(return_value=httpx.Response(429, json={"reason": "Too many"}))
    with pytest.raises(UpstreamServiceError, match="rate limit"):
        fetch([(40.0, -100.0)])
    assert route.call_count == 2


def test_api_error_reason_is_surfaced(upstream):
    upstream.get(host="api.open-meteo.com").mock(
        return_value=httpx.Response(400, json={"error": True, "reason": "Parameter 'start_date' is out of range"})
    )
    with pytest.raises(UpstreamServiceError, match="out of range"):
        fetch([(40.0, -100.0)])


def test_forecast_window_spans_at_least_48_hours_and_the_whole_trip():
    departure = datetime.now(UTC) + timedelta(hours=3)
    start, end = weather.forecast_window(departure, departure + timedelta(hours=5))
    assert start == departure.date() and end == departure.date() + timedelta(days=2)

    start, end = weather.forecast_window(departure, departure + timedelta(days=4))
    assert end == (departure + timedelta(days=4)).date()
