"""Hourly forecasts from Open-Meteo, batched across many coordinates.

* Coordinates are snapped to a 0.1° grid (~11 km, about the resolution of the
  forecast models) and deduplicated, so overlapping routes and nearby
  checkpoints share a single lookup.
* Up to 100 locations go in one request (Open-Meteo accepts comma-separated
  latitude/longitude lists), with a few requests in flight at once.
* Each location's series is cached for 30 minutes.
"""

import asyncio
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx
from django.conf import settings
from django.core.cache import cache

from .errors import UpstreamServiceError
from .http import get_json

SERVICE = "Open-Meteo"
HOURLY_VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall", "temperature_2m")
GRID_DEGREES = 0.1
MAX_LOCATIONS_PER_REQUEST = 100
MAX_CONCURRENT_REQUESTS = 4
MAX_FORECAST_DAYS_AHEAD = 15  # Open-Meteo forecasts cover today + 15 days

LatLon = tuple[float, float]

_SPEED_TO_MPH = {"mp/h": 1.0, "mph": 1.0, "km/h": 0.621371, "m/s": 2.236936, "kn": 1.150779}
_DEPTH_TO_INCHES = {"inch": 1.0, "in": 1.0, "mm": 1 / 25.4, "cm": 1 / 2.54}


@dataclass(frozen=True)
class WeatherSample:
    time: datetime
    wind_mph: float
    wind_gust_mph: float
    rain_in: float
    snow_in: float
    temp_f: float | None

    def to_dict(self) -> dict:
        return {
            "forecast_hour": iso_utc(self.time),
            "wind_mph": round(self.wind_mph, 1),
            "wind_gust_mph": round(self.wind_gust_mph, 1),
            "rain_in": round(self.rain_in, 3),
            "snow_in": round(self.snow_in, 3),
            "temp_f": None if self.temp_f is None else round(self.temp_f, 1),
        }


@dataclass(frozen=True)
class HourlyForecast:
    """A contiguous hourly series starting at ``start`` (UTC, on the hour)."""

    start: datetime
    wind_mph: tuple[float, ...]
    gust_mph: tuple[float, ...]
    rain_in: tuple[float, ...]  # rain + showers, accumulated over the preceding hour
    snow_in: tuple[float, ...]  # accumulated over the preceding hour
    temp_f: tuple[float | None, ...]

    def sample(self, when: datetime) -> WeatherSample:
        """Weather a truck meets at ``when``.

        Wind is an instantaneous value, so the nearest hour is used. Rain and
        snow are totals for the hour *ending* at each timestamp, so the hour
        bucket that contains ``when`` is used (the next hour mark, ceil).
        """
        hours = (when - self.start).total_seconds() / 3600
        nearest = self._clamp(math.floor(hours + 0.5))
        bucket = self._clamp(math.ceil(hours - 1e-9))
        return WeatherSample(
            time=self.start + timedelta(hours=nearest),
            wind_mph=self.wind_mph[nearest],
            wind_gust_mph=self.gust_mph[nearest],
            rain_in=self.rain_in[bucket],
            snow_in=self.snow_in[bucket],
            temp_f=self.temp_f[nearest],
        )

    def _clamp(self, index: int) -> int:
        return min(max(index, 0), len(self.wind_mph) - 1)


def forecast_window(departure: datetime, last_needed: datetime) -> tuple[date, date]:
    """UTC date range to request.

    It always spans at least departure day + 2 days (enough for the 0–48 h
    heatmap), so the route analysis and the heatmap for the same trip share
    cache entries.
    """
    start = departure.astimezone(UTC).date()
    end = max(start + timedelta(days=2), last_needed.astimezone(UTC).date())
    latest = datetime.now(UTC).date() + timedelta(days=MAX_FORECAST_DAYS_AHEAD)
    return start, min(end, max(latest, start))


def snap(lat: float, lon: float) -> LatLon:
    return (round(round(lat / GRID_DEGREES) * GRID_DEGREES, 4), round(round(lon / GRID_DEGREES) * GRID_DEGREES, 4))


async def fetch_forecasts(
    client: httpx.AsyncClient, points: Sequence[LatLon], start_date: date, end_date: date
) -> list[HourlyForecast]:
    """Hourly forecasts for ``points`` (lat, lon), in the same order as the input."""
    snapped = [snap(lat, lon) for lat, lon in points]
    unique = list(dict.fromkeys(snapped))

    results: dict[LatLon, HourlyForecast] = {}
    missing: list[LatLon] = []
    for point in unique:
        cached = cache.get(_cache_key(point, start_date, end_date))
        if cached is not None:
            results[point] = cached
        else:
            missing.append(point)

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def load(chunk: list[LatLon]) -> None:
        async with semaphore:
            forecasts = await _request(client, chunk, start_date, end_date)
        for point, forecast in zip(chunk, forecasts):
            results[point] = forecast
            cache.set(_cache_key(point, start_date, end_date), forecast, settings.WEATHER_CACHE_SECONDS)

    chunks = [missing[i : i + MAX_LOCATIONS_PER_REQUEST] for i in range(0, len(missing), MAX_LOCATIONS_PER_REQUEST)]
    await asyncio.gather(*(load(chunk) for chunk in chunks))
    return [results[point] for point in snapped]


def _cache_key(point: LatLon, start_date: date, end_date: date) -> str:
    return f"wx:{point[0]:.1f}:{point[1]:.1f}:{start_date.isoformat()}:{end_date.isoformat()}"


async def _request(
    client: httpx.AsyncClient, points: list[LatLon], start_date: date, end_date: date
) -> list[HourlyForecast]:
    data = await get_json(
        client,
        f"{settings.OPEN_METEO_BASE_URL}/v1/forecast",
        params={
            "latitude": ",".join(f"{lat:.4f}" for lat, _ in points),
            "longitude": ",".join(f"{lon:.4f}" for _, lon in points),
            "hourly": ",".join(HOURLY_VARIABLES),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "temperature_unit": "fahrenheit",
            "timezone": "GMT",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        },
        service=SERVICE,
    )
    locations = data if isinstance(data, list) else [data]
    if len(locations) != len(points):
        raise UpstreamServiceError(SERVICE, f"returned {len(locations)} locations for {len(points)} requested")
    try:
        return [parse_location(location) for location in locations]
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise UpstreamServiceError(SERVICE, "returned malformed hourly data") from exc


def parse_location(location: dict) -> HourlyForecast:
    """Convert one Open-Meteo location payload into a HourlyForecast (inches, mph, °F)."""
    hourly = location["hourly"]
    units = location.get("hourly_units") or {}
    times = hourly["time"]
    if not times:
        raise ValueError("empty hourly series")

    speed = _factor(_SPEED_TO_MPH, units.get("wind_speed_10m", "mp/h"))
    gust = _factor(_SPEED_TO_MPH, units.get("wind_gusts_10m", "mp/h"))
    rain = _factor(_DEPTH_TO_INCHES, units.get("rain", "inch"))
    showers = _factor(_DEPTH_TO_INCHES, units.get("showers", "inch"))
    snow = _factor(_DEPTH_TO_INCHES, units.get("snowfall", "inch"))
    celsius = units.get("temperature_2m", "°F") == "°C"

    def series(name: str) -> list[float]:
        # Missing hours come back as null: treat them as calm/dry.
        values = hourly.get(name) or [None] * len(times)
        return [float(v) if v is not None else 0.0 for v in values]

    temps = [
        None if t is None else (t * 9 / 5 + 32 if celsius else float(t))
        for t in (hourly.get("temperature_2m") or [None] * len(times))
    ]
    return HourlyForecast(
        start=datetime.fromisoformat(times[0]).replace(tzinfo=UTC),
        wind_mph=tuple(round(v * speed, 1) for v in series("wind_speed_10m")),
        gust_mph=tuple(round(v * gust, 1) for v in series("wind_gusts_10m")),
        rain_in=tuple(round(r * rain + s * showers, 3) for r, s in zip(series("rain"), series("showers"))),
        snow_in=tuple(round(v * snow, 3) for v in series("snowfall")),
        temp_f=tuple(temps),
    )


def _factor(table: dict[str, float], unit: str) -> float:
    try:
        return table[unit.strip().lower()]
    except KeyError:
        raise UpstreamServiceError(SERVICE, f"returned an unsupported unit '{unit}'") from None


def iso_utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
