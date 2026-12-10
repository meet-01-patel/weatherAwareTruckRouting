from datetime import UTC, datetime, timedelta

import pytest

from routing.services.geo import METERS_PER_MILE, haversine_miles
from routing.services.sampler import build_profile, sample_checkpoints

from .conftest import MILES_PER_DEG_LAT, meridian_line, polyline_through

DEPART = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)


def test_checkpoints_every_interval_with_eta_at_uniform_speed():
    profile = build_profile(meridian_line(100, points=11), duration_seconds=2 * 3600)  # 50 mph
    cps = sample_checkpoints(profile, 25, DEPART)

    assert [round(cp.distance_miles, 6) for cp in cps] == [0, 25, 50, 75, 100]
    assert cps[1].lat == pytest.approx(35 + 25 / MILES_PER_DEG_LAT, abs=1e-6)
    assert cps[1].lon == pytest.approx(-100.0)
    assert [cp.eta - DEPART for cp in cps] == [timedelta(minutes=m) for m in (0, 30, 60, 90, 120)]


def test_destination_is_always_a_checkpoint_and_segments_split_at_midpoints():
    profile = build_profile(meridian_line(60), duration_seconds=3600)
    cps = sample_checkpoints(profile, 25, DEPART)

    assert [round(cp.distance_miles, 6) for cp in cps] == [0, 25, 50, 60]
    assert [round(cp.segment_miles, 6) for cp in cps] == [12.5, 25, 17.5, 5]
    assert (cps[-1].lon, cps[-1].lat) == pytest.approx(profile.coords[-1])


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_segment_miles_sum_to_route_distance(interval):
    zigzag = polyline_through([(-90, 40), (-91, 41), (-92.5, 40.2), (-94, 41.7), (-95, 40)], step_miles=3)
    profile = build_profile(zigzag, duration_seconds=5 * 3600)
    cps = sample_checkpoints(profile, interval, DEPART)

    assert sum(cp.segment_miles for cp in cps) == pytest.approx(profile.distance_miles)
    assert all(b.distance_miles - a.distance_miles == pytest.approx(interval) for a, b in zip(cps, cps[1:-1]))
    assert all(a.eta <= b.eta for a, b in zip(cps, cps[1:]))


def test_eta_follows_per_segment_duration_annotations():
    # Three 10-mile segments: fast, slow (city), fast.
    line = meridian_line(30, points=4)
    profile = build_profile(line, duration_seconds=3000, segment_durations=[600, 1800, 600])
    cps = sample_checkpoints(profile, 10, DEPART)

    assert [(cp.eta - DEPART).total_seconds() for cp in cps] == pytest.approx([0, 600, 2400, 3000])
    # Halfway through the slow segment.
    assert profile.seconds_at(15) == pytest.approx(1500)


def test_annotations_are_scaled_to_the_reported_duration():
    profile = build_profile(meridian_line(30, points=4), duration_seconds=600, segment_durations=[100, 100, 100])
    assert profile.duration_seconds == pytest.approx(600)
    assert profile.seconds_at(10) == pytest.approx(200)


def test_mismatched_annotations_fall_back_to_proportional_time():
    profile = build_profile(meridian_line(30, points=4), duration_seconds=900, segment_durations=[1, 2])
    assert profile.seconds_at(10) == pytest.approx(300)


def test_distance_is_scaled_to_provider_distance():
    line = meridian_line(100, points=11)
    profile = build_profile(line, distance_meters=110 * METERS_PER_MILE, duration_seconds=3600)
    assert profile.distance_miles == pytest.approx(110)
    assert profile.point_at(110) == pytest.approx(line[-1])


def test_slice_and_resample():
    profile = build_profile(meridian_line(25, points=6))
    part = profile.slice(7, 13)
    assert haversine_miles(part[0], part[-1]) == pytest.approx(6, rel=1e-6)
    assert len(part) == 3  # start, the vertex at mile 10, end

    resampled = profile.resample(10)
    assert len(resampled) == 4  # miles 0, 10, 20, 25
    assert resampled[-1] == pytest.approx(profile.coords[-1])


def test_degenerate_single_point_route():
    profile = build_profile([(-100.0, 35.0)])
    cps = sample_checkpoints(profile, 25, DEPART)
    assert len(cps) == 1
    assert cps[0].eta == DEPART
    assert cps[0].segment_miles == 0
