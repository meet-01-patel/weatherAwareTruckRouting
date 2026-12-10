"""0–48 hour weather-risk heatmap over the trip corridor.

The corridor is a grid of points within ``buffer_miles`` of any route (or
every grid point inside a bounding box). The full 0–48 h risk intensity for
every point is computed up front, so the frontend slider can scrub frames
locally at 60 fps without any further API calls.
"""

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from . import weather
from .geo import Coord, haversine_miles
from .http import async_client
from .risk_engine import risk_intensity
from .sampler import build_profile

DEFAULT_BUFFER_MILES = 25.0
MAX_GRID_POINTS = 300  # Open-Meteo counts every location as one API call
# Multiples of the 0.1° weather grid, so heatmap points snap onto it exactly.
SPACING_STEPS_DEG = (0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5, 2.0)
MILES_PER_DEG_LAT = 69.05


def corridor_grid(
    lines: Sequence[Sequence[Coord]] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    *,
    buffer_miles: float = DEFAULT_BUFFER_MILES,
    max_points: int = MAX_GRID_POINTS,
) -> tuple[list[Coord], float]:
    """Grid points (lon, lat) covering the corridor, plus the spacing used (degrees).

    The spacing starts fine and coarsens until the grid has ``max_points`` or fewer.
    """
    if not lines and bbox is None:
        raise ValueError("Provide corridor lines or a bounding box.")
    cells: set[tuple[int, int]] = set()
    for spacing in SPACING_STEPS_DEG:
        cells = _bbox_cells(bbox, spacing) if bbox is not None else _corridor_cells(lines or [], spacing, buffer_miles)
        if len(cells) <= max_points:
            break
    points = sorted((round(i * spacing, 4), round(j * spacing, 4)) for i, j in cells)
    return points, spacing


def _corridor_cells(lines: Sequence[Sequence[Coord]], spacing: float, buffer_miles: float) -> set[tuple[int, int]]:
    """Grid cells whose centre lies within ``buffer_miles`` of any line.

    Lines are resampled densely and the cells around each sample are checked.
    That costs O(samples × nearby cells), with no point-to-segment search.
    """
    step = min(5.0, spacing * MILES_PER_DEG_LAT / 2)
    cells: set[tuple[int, int]] = set()
    for line in lines:
        for lon, lat in build_profile(line).resample(step):
            lat_reach = buffer_miles / MILES_PER_DEG_LAT
            lon_reach = buffer_miles / (MILES_PER_DEG_LAT * max(math.cos(math.radians(lat)), 0.05))
            for i in range(math.floor((lon - lon_reach) / spacing), math.ceil((lon + lon_reach) / spacing) + 1):
                for j in range(math.floor((lat - lat_reach) / spacing), math.ceil((lat + lat_reach) / spacing) + 1):
                    if (i, j) not in cells and haversine_miles((lon, lat), (i * spacing, j * spacing)) <= buffer_miles:
                        cells.add((i, j))
    return cells


def _bbox_cells(bbox: tuple[float, float, float, float], spacing: float) -> set[tuple[int, int]]:
    min_lon, min_lat, max_lon, max_lat = bbox
    return {
        (i, j)
        for i in range(math.ceil(min_lon / spacing), math.floor(max_lon / spacing) + 1)
        for j in range(math.ceil(min_lat / spacing), math.floor(max_lat / spacing) + 1)
    }


async def corridor_heatmap(
    *,
    departure: datetime,
    load_lbs: float,
    lines: Sequence[Sequence[Coord]] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    hours: int = 48,
) -> dict:
    """Pre-computed risk intensity for every corridor point at every hour 0..``hours``."""
    points, spacing = corridor_grid(lines, bbox)
    start = departure.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    hour_times = [start + timedelta(hours=h) for h in range(hours + 1)]

    async with async_client() as client:
        forecasts = await weather.fetch_forecasts(
            client,
            [(lat, lon) for lon, lat in points],
            *weather.forecast_window(start, hour_times[-1]),
        )

    intensity: list[list[float]] = []
    peak_level: list[int] = []
    for when in hour_times:
        frame = []
        for forecast in forecasts:
            sample = forecast.sample(when)
            frame.append(risk_intensity(sample.wind_mph, sample.rain_in, sample.snow_in, load_lbs))
        intensity.append([round(v, 3) for v in frame])
        peak_level.append(min(int(max(frame, default=0.0) * 5 + 1e-9) + 1, 5))

    return {
        "start_time": weather.iso_utc(start),
        "hours": hours,
        "hour_times": [weather.iso_utc(t) for t in hour_times],
        "grid_spacing_deg": spacing,
        "points": [[lon, lat] for lon, lat in points],
        "intensity": intensity,
        "peak_level": peak_level,
        "load_weight_lbs": load_lbs,
    }
