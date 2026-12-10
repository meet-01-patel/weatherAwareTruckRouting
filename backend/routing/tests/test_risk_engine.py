import itertools

import pytest

from routing.services.risk_engine import RiskLevel as L
from routing.services.risk_engine import (
    assess,
    explain_recommendation,
    load_override,
    rain_level,
    rank_routes,
    risk_intensity,
    snow_level,
    summarize_route,
    wind_level,
)


def summary(low=0.0, moderate=0.0, high=0.0, severe=0.0, no_travel=0.0, duration=3600):
    segments = [(low, L.LOW), (moderate, L.MODERATE), (high, L.HIGH), (severe, L.SEVERE), (no_travel, L.NO_TRAVEL)]
    return summarize_route([s for s in segments if s[0] > 0], duration_seconds=duration)


# --------------------------------------------------------------------------- #
# Base weather thresholds
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "mph, expected",
    [
        (0, L.LOW), (24.9, L.LOW),
        (25, L.MODERATE), (34.9, L.MODERATE),
        (35, L.HIGH), (44.9, L.HIGH),
        (45, L.SEVERE), (54.9, L.SEVERE),
        (55, L.NO_TRAVEL), (90, L.NO_TRAVEL),
    ],
)  # fmt: skip
def test_wind_thresholds(mph, expected):
    assert wind_level(mph) == expected


@pytest.mark.parametrize(
    "inches, expected",
    [
        (0, L.LOW), (0.09, L.LOW),
        (0.10, L.MODERATE), (0.25, L.MODERATE),
        (0.26, L.HIGH), (0.50, L.HIGH),
        (0.51, L.SEVERE), (1.00, L.SEVERE),
        (1.01, L.NO_TRAVEL), (4.0, L.NO_TRAVEL),
    ],
)  # fmt: skip
def test_rain_thresholds(inches, expected):
    assert rain_level(inches) == expected


@pytest.mark.parametrize(
    "inches, expected",
    [
        (0, L.LOW), (0.49, L.LOW),
        (0.5, L.MODERATE), (1.0, L.MODERATE),
        (1.01, L.HIGH), (2.0, L.HIGH),
        (2.01, L.SEVERE), (3.0, L.SEVERE),
        (3.01, L.NO_TRAVEL), (8.0, L.NO_TRAVEL),
    ],
)  # fmt: skip
def test_snow_thresholds(inches, expected):
    assert snow_level(inches) == expected


def test_checkpoint_takes_worst_factor():
    result = assess(wind_mph=10, rain_in=0.3, snow_in=0.6, load_lbs=0)
    assert result.level == L.HIGH
    assert (result.wind, result.rain, result.snow, result.load_override) == (L.LOW, L.HIGH, L.MODERATE, None)
    assert result.to_dict()["factors"] == {"wind": 1, "rain": 3, "snow": 2, "load_override": None}


def test_calm_conditions_are_low_with_reason():
    result = assess(5, 0, 0, 80_000)
    assert result.level == L.LOW
    assert result.reasons == ("Conditions within safe limits",)


# --------------------------------------------------------------------------- #
# Load-weight overrides
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "wind, load, expected",
    [
        # wind >= 55 → No Travel for any load
        (55, 0, L.NO_TRAVEL),
        (70, 10_000, L.NO_TRAVEL),
        # wind 45–54 + load > 30,000 → No Travel
        (50, 30_000, L.SEVERE),
        (50, 30_001, L.NO_TRAVEL),
        (45, 45_000, L.NO_TRAVEL),
        (54.9, 80_000, L.NO_TRAVEL),
        # wind 35–44 + load > 40,000 → Severe
        (40, 40_000, L.HIGH),
        (40, 40_001, L.SEVERE),
        (35, 45_000, L.SEVERE),
        (44.9, 80_000, L.SEVERE),
        (40, 35_000, L.HIGH),  # the 30k rule only applies to 45–54 mph
        # below 35 mph weight never matters
        (34.9, 80_000, L.MODERATE),
        (10, 80_000, L.LOW),
    ],
)
def test_load_weight_overrides(wind, load, expected):
    assert assess(wind, 0, 0, load).level == expected


def test_override_is_reported_in_reasons():
    result = assess(38, 0, 0, 45_000)
    assert result.load_override == L.SEVERE
    assert any("45,000 lb load" in r and "Severe" in r for r in result.reasons)


def test_override_never_lowers_a_worse_weather_level():
    # wind 40 + heavy load → Severe, but snow 3.5 in/hr is No Travel on its own
    assert assess(40, 0, 3.5, 45_000).level == L.NO_TRAVEL
    assert load_override(40, 45_000) == L.SEVERE


def test_no_override_without_heavy_load():
    assert load_override(50, 30_000) is None
    assert load_override(40, 40_000) is None


# --------------------------------------------------------------------------- #
# Heatmap intensity
# --------------------------------------------------------------------------- #

_WIND = [0, 12, 25, 30, 35, 44.9, 45, 50, 55, 80]
_RAIN = [0, 0.1, 0.25, 0.3, 0.5, 0.75, 1.0, 1.5, 3]
_SNOW = [0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 9]
_LOAD = [0, 35_000, 45_000]


@pytest.mark.parametrize("wind, rain, snow, load", list(itertools.product(_WIND, _RAIN[::2], _SNOW[::2], _LOAD)))
def test_intensity_is_consistent_with_discrete_level(wind, rain, snow, load):
    intensity = risk_intensity(wind, rain, snow, load)
    assert 0 <= intensity < 1
    assert int(intensity * 5 + 1e-9) + 1 == assess(wind, rain, snow, load).level


def test_intensity_grows_with_wind():
    values = [risk_intensity(w, 0, 0, 0) for w in range(0, 80, 2)]
    assert values == sorted(values)


# --------------------------------------------------------------------------- #
# Route summaries
# --------------------------------------------------------------------------- #


def test_route_summary_mileage_and_distance_weighted_average():
    s = summary(low=10, high=5, severe=2, no_travel=3)
    assert s.distance_miles == 20
    assert s.severe_miles == 5  # Severe + No Travel
    assert s.no_travel_miles == 3
    assert s.high_miles == 5
    assert s.avg_risk == pytest.approx((10 * 1 + 5 * 3 + 2 * 4 + 3 * 5) / 20)
    assert s.max_risk == L.NO_TRAVEL
    d = s.to_dict()
    assert d["risk_breakdown"] == {"low": 10, "moderate": 0, "high": 5, "severe": 2, "no_travel": 3}
    assert d["max_risk_label"] == "No Travel"


def test_empty_route_summary_is_low():
    s = summarize_route([], duration_seconds=0)
    assert (s.distance_miles, s.avg_risk, s.max_risk) == (0, 1.0, L.LOW)


# --------------------------------------------------------------------------- #
# Ranking
# --------------------------------------------------------------------------- #


def test_route_without_no_travel_wins_even_with_more_severe_miles():
    a = summary(low=99, no_travel=1)
    b = summary(low=50, severe=50)
    assert rank_routes([a, b]) == [1, 0]
    assert explain_recommendation(b, a) == "Only route option without any No Travel segments."


def test_rule_1_fewest_severe_and_no_travel_miles():
    a = summary(low=90, severe=10)
    b = summary(low=80, severe=5, high=15)  # more High miles, but fewer Severe
    assert rank_routes([a, b]) == [1, 0]
    assert explain_recommendation(b, a).startswith("Fewest Severe/No Travel miles (5.0 vs 10.0)")


def test_rule_2_fewest_high_miles_when_severe_ties():
    a = summary(low=80, severe=5, high=15)
    b = summary(low=70, severe=5, high=5, moderate=20)
    assert rank_routes([a, b]) == [1, 0]
    assert "fewest High-risk miles" in explain_recommendation(b, a)


def test_rule_3_lowest_average_risk_when_severe_and_high_tie():
    a = summary(low=50, moderate=50)
    b = summary(low=100)
    assert rank_routes([a, b]) == [1, 0]
    assert "lowest average risk (1.00 vs 1.50)" in explain_recommendation(b, a)


def test_rule_4_shortest_time_when_risk_ties():
    a = summary(low=100, duration=7200)
    b = summary(low=100, duration=6000)
    assert rank_routes([a, b]) == [1, 0]
    assert "shortest travel time (1h 40m vs 2h 00m)" in explain_recommendation(b, a)


def test_full_tie_keeps_provider_order():
    a, b = summary(low=100), summary(low=100)
    assert rank_routes([a, b]) == [0, 1]
    assert "Tied" in explain_recommendation(a, b)


def test_float_noise_does_not_decide_ranking():
    a = summary(low=90, severe=10.04)
    b = summary(low=85, severe=10.01, high=5)
    # 10.04 vs 10.01 rounds to the same 10.0 → falls through to High miles
    assert rank_routes([a, b]) == [0, 1]


def test_three_routes_full_ordering():
    no_travel = summary(low=100, no_travel=2)
    severe = summary(low=90, severe=10)
    clean_slow = summary(low=120, duration=9000)
    assert rank_routes([no_travel, severe, clean_slow]) == [2, 1, 0]


def test_single_route_explanation():
    assert explain_recommendation(summary(low=10), None) == "Only route available."


def test_load_weight_can_change_the_recommendation():
    """Route A crosses a 50 mph wind zone; Route B a longer stretch of heavy rain."""

    def route(load, windy_miles, rainy_miles):
        segments = [(100, assess(5, 0, 0, load).level)]
        segments += [(windy_miles, assess(50, 0, 0, load).level)]
        segments += [(rainy_miles, assess(5, 0.7, 0, load).level)]
        return summarize_route(segments, 3600)

    light = [route(20_000, 10, 0), route(20_000, 0, 30)]
    heavy = [route(45_000, 10, 0), route(45_000, 0, 30)]
    assert rank_routes(light) == [0, 1]  # 10 Severe miles beat 30 Severe miles
    assert rank_routes(heavy) == [1, 0]  # heavy load turns the wind zone into No Travel
