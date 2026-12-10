import asyncio
from datetime import timedelta

import pytest

from routing.services import weather
from routing.services.corridor import corridor_grid, corridor_heatmap
from routing.services.geo import haversine_miles
from routing.services.sampler import build_profile

from .conftest import future_departure, meridian_line, mock_open_meteo, polyline_through


def min_distance(point, line_samples):
    return min(haversine_miles(point, s) for s in line_samples)


def test_grid_stays_within_buffer_and_covers_the_route():
    line = polyline_through([(-100, 35), (-99, 36.5), (-100.5, 38)])
    points, spacing = corridor_grid([line], buffer_miles=25)
    samples = build_profile(line).resample(1)

    assert points
    assert all(min_distance(p, samples) <= 25 + 2.5 for p in points)
    # Every stretch of the route has a grid point nearby.
    cell_diagonal = spacing * 69.05 * 1.5
    assert all(min_distance(s, points) <= cell_diagonal for s in samples[::10])


def test_grid_points_sit_on_the_weather_lattice():
    points, _ = corridor_grid([meridian_line(150)])
    assert all(weather.snap(lat, lon) == (lat, lon) for lon, lat in points)


def test_long_corridors_coarsen_to_respect_the_point_cap():
    line = polyline_through([(-87.6, 41.9), (-105.0, 39.7)])  # ~920 miles
    fine, fine_spacing = corridor_grid([meridian_line(80)])
    coarse, coarse_spacing = corridor_grid([line, polyline_through([(-87.6, 41.9), (-96, 43), (-105.0, 39.7)])])

    assert fine_spacing == 0.2
    assert len(coarse) <= 300
    assert coarse_spacing > 0.2


def test_bbox_grid():
    points, spacing = corridor_grid(bbox=(-101.0, 35.0, -99.0, 36.0))
    assert spacing == 0.2
    assert len(points) == 11 * 6
    assert min(points) == (-101.0, 35.0) and max(points) == (-99.0, 36.0)


def test_requires_lines_or_bbox():
    with pytest.raises(ValueError):
        corridor_grid()


def test_heatmap_frames(upstream):
    departure = future_departure() + timedelta(minutes=40)
    start = departure.replace(minute=0)

    def storm_builds(lat, lon, when):
        hours = (when - start).total_seconds() / 3600
        return {"wind": max(0.0, min(60.0, hours * 1.5))}

    mock_open_meteo(upstream, conditions=storm_builds)
    result = asyncio.run(corridor_heatmap(departure=departure, load_lbs=0, lines=[meridian_line(120)], hours=48))

    assert result["start_time"] == weather.iso_utc(start)
    assert len(result["hour_times"]) == 49
    assert len(result["intensity"]) == 49
    assert all(len(frame) == len(result["points"]) for frame in result["intensity"])
    assert all(0 <= v < 1 for frame in result["intensity"] for v in frame)
    # wind 0 → 60 mph over 40 h: Low at the start, No Travel at the end
    assert result["peak_level"][0] == 1
    assert result["peak_level"][-1] == 5
    assert result["peak_level"] == sorted(result["peak_level"])
