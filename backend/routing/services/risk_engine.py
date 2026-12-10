"""Weather risk rules, load-weight overrides and route ranking (PROJECT_SPEC §4).

Boundary interpretation (the spec's ranges share their end points):

* Wind ranges are integer-style and the top band is ``>= 55``, so every band is
  lower-inclusive: 25 → Moderate, 35 → High, 45 → Severe, 55 → No Travel.
* Rain and snow start with ``< 0.10`` / ``< 0.5`` (so the first edge belongs to
  Moderate) and end with ``> 1.00`` / ``> 3.0`` (so the last edge belongs to
  Severe). Every edge in between therefore belongs to the lower band:
  rain 0.25 → Moderate, 0.50 → High, 1.00 → Severe; snow 1.0 → Moderate,
  2.0 → High, 3.0 → Severe.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 1
    MODERATE = 2
    HIGH = 3
    SEVERE = 4
    NO_TRAVEL = 5

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def key(self) -> str:
        return self.name.lower()


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}

# Lower edges of the Moderate, High, Severe and No Travel bands.
WIND_EDGES_MPH = (25.0, 35.0, 45.0, 55.0)
RAIN_EDGES_IN_PER_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_EDGES_IN_PER_HR = (0.5, 1.0, 2.0, 3.0)

# Load-weight overrides (strictly greater than).
NO_TRAVEL_LOAD_LBS = 30_000  # with wind 45–54 mph
SEVERE_LOAD_LBS = 40_000  # with wind 35–44 mph

# Values at which the open-ended top band is drawn as fully saturated on the heatmap.
_HEATMAP_CAPS = {"wind": 70.0, "rain": 2.0, "snow": 5.0}


def wind_level(mph: float) -> RiskLevel:
    """Lower-inclusive bands: [25, 35) is Moderate … ≥ 55 is No Travel."""
    return RiskLevel(1 + sum(mph >= edge for edge in WIND_EDGES_MPH))


def rain_level(in_per_hr: float) -> RiskLevel:
    return _upper_inclusive_level(in_per_hr, RAIN_EDGES_IN_PER_HR)


def snow_level(in_per_hr: float) -> RiskLevel:
    return _upper_inclusive_level(in_per_hr, SNOW_EDGES_IN_PER_HR)


def _upper_inclusive_level(value: float, edges: tuple[float, ...]) -> RiskLevel:
    """``< edges[0]`` is Low; above that each band includes its upper edge."""
    if value < edges[0]:
        return RiskLevel.LOW
    return RiskLevel(2 + sum(value > edge for edge in edges[1:]))


def load_override(wind_mph: float, load_lbs: float) -> RiskLevel | None:
    """Wind + weight rules. Wind ≥ 55 mph is already No Travel for any load via the base table."""
    wind = wind_level(wind_mph)
    if wind == RiskLevel.SEVERE and load_lbs > NO_TRAVEL_LOAD_LBS:
        return RiskLevel.NO_TRAVEL
    if wind == RiskLevel.HIGH and load_lbs > SEVERE_LOAD_LBS:
        return RiskLevel.SEVERE
    return None


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    load_override: RiskLevel | None
    reasons: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "level": int(self.level),
            "label": self.level.label,
            "factors": {
                "wind": int(self.wind),
                "rain": int(self.rain),
                "snow": int(self.snow),
                "load_override": int(self.load_override) if self.load_override else None,
            },
            "reasons": list(self.reasons),
        }


def assess(wind_mph: float, rain_in: float, snow_in: float, load_lbs: float) -> RiskAssessment:
    """Classify one checkpoint: the worst of wind, rain, snow and the load override."""
    wind = wind_level(wind_mph)
    rain = rain_level(rain_in)
    snow = snow_level(snow_in)
    override = load_override(wind_mph, load_lbs)
    level = max(wind, rain, snow, override or RiskLevel.LOW)

    reasons: list[str] = []
    if wind > RiskLevel.LOW:
        reasons.append(f"Wind {wind_mph:.0f} mph ({wind.label})")
    if rain > RiskLevel.LOW:
        reasons.append(f"Rain {rain_in:.2f} in/hr ({rain.label})")
    if snow > RiskLevel.LOW:
        reasons.append(f"Snow {snow_in:.2f} in/hr ({snow.label})")
    if override is not None:
        reasons.append(f"Wind {wind_mph:.0f} mph with {load_lbs:,.0f} lb load → {override.label}")
    if not reasons:
        reasons.append("Conditions within safe limits")
    return RiskAssessment(level, wind, rain, snow, override, tuple(reasons))


def risk_intensity(wind_mph: float, rain_in: float, snow_in: float, load_lbs: float) -> float:
    """Continuous 0–1 score for the heatmap, consistent with the discrete level.

    ``score = (level - 1 + progress through that level's band) / 5``, so
    ``int(score * 5) + 1`` always equals the level from :func:`assess`.
    """
    candidates = [
        _band_score(wind_mph, wind_level(wind_mph), WIND_EDGES_MPH, _HEATMAP_CAPS["wind"]),
        _band_score(rain_in, rain_level(rain_in), RAIN_EDGES_IN_PER_HR, _HEATMAP_CAPS["rain"]),
        _band_score(snow_in, snow_level(snow_in), SNOW_EDGES_IN_PER_HR, _HEATMAP_CAPS["snow"]),
    ]
    override = load_override(wind_mph, load_lbs)
    if override is not None:
        candidates.append(float(override - 1))
    return max(candidates) / 5


def _band_score(value: float, level: RiskLevel, edges: tuple[float, ...], cap: float) -> float:
    bounds = (0.0, *edges, cap)
    low, high = bounds[level - 1], bounds[level]
    progress = (value - low) / (high - low) if high > low else 0.0
    return (level - 1) + min(max(progress, 0.0), 0.999)


# --------------------------------------------------------------------------- #
# Route summaries & ranking
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class RouteRiskSummary:
    distance_miles: float
    duration_seconds: float
    miles_by_level: dict[RiskLevel, float] = field(default_factory=dict)
    avg_risk: float = 1.0
    max_risk: RiskLevel = RiskLevel.LOW

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level.get(RiskLevel.NO_TRAVEL, 0.0)

    @property
    def severe_miles(self) -> float:
        """Severe + No Travel miles (ranking rule 1)."""
        return self.miles_by_level.get(RiskLevel.SEVERE, 0.0) + self.no_travel_miles

    @property
    def high_miles(self) -> float:
        return self.miles_by_level.get(RiskLevel.HIGH, 0.0)

    def to_dict(self) -> dict:
        return {
            "distance_miles": round(self.distance_miles, 1),
            "duration_seconds": round(self.duration_seconds),
            "severe_miles": round(self.severe_miles, 1),
            "no_travel_miles": round(self.no_travel_miles, 1),
            "high_miles": round(self.high_miles, 1),
            "avg_risk": round(self.avg_risk, 2),
            "max_risk": int(self.max_risk),
            "max_risk_label": self.max_risk.label,
            "risk_breakdown": {
                level.key: round(self.miles_by_level.get(level, 0.0), 1) for level in RiskLevel
            },
        }


def summarize_route(segments: Iterable[tuple[float, RiskLevel]], duration_seconds: float) -> RouteRiskSummary:
    """Aggregate (miles, level) stretches into a route summary.

    ``avg_risk`` is weighted by distance, so a long stretch of bad weather counts
    for more than a single bad checkpoint.
    """
    miles_by_level = {level: 0.0 for level in RiskLevel}
    levels_seen: list[RiskLevel] = []
    for miles, level in segments:
        miles_by_level[level] += miles
        levels_seen.append(level)

    total = sum(miles_by_level.values())
    if total > 0:
        avg = sum(level * miles for level, miles in miles_by_level.items()) / total
    elif levels_seen:
        avg = sum(levels_seen) / len(levels_seen)
    else:
        avg = float(RiskLevel.LOW)
    return RouteRiskSummary(
        distance_miles=total,
        duration_seconds=duration_seconds,
        miles_by_level=miles_by_level,
        avg_risk=avg,
        max_risk=max(levels_seen, default=RiskLevel.LOW),
    )


def ranking_key(summary: RouteRiskSummary) -> tuple:
    """Strict priority order from the spec, preferring routes with no No Travel miles at all.

    Miles are rounded to 0.1 and the average to 0.01 so float noise cannot
    decide a ranking that should fall through to the next criterion.
    """
    return (
        summary.no_travel_miles > 0,
        round(summary.severe_miles, 1),
        round(summary.high_miles, 1),
        round(summary.avg_risk, 2),
        summary.duration_seconds,
    )


def rank_routes(summaries: Sequence[RouteRiskSummary]) -> list[int]:
    """Indices of ``summaries`` from best to worst. Full ties keep provider order."""
    return sorted(range(len(summaries)), key=lambda i: ranking_key(summaries[i]))


def explain_recommendation(best: RouteRiskSummary, runner_up: RouteRiskSummary | None) -> str:
    """One sentence naming the first ranking criterion that separated the two routes."""
    if runner_up is None:
        return "Only route available."
    a, b = ranking_key(best), ranking_key(runner_up)
    if a[0] != b[0]:
        return "Only route option without any No Travel segments."
    if a[1] != b[1]:
        return f"Fewest Severe/No Travel miles ({a[1]:.1f} vs {b[1]:.1f})."
    if a[2] != b[2]:
        return f"Same Severe/No Travel exposure; fewest High-risk miles ({a[2]:.1f} vs {b[2]:.1f})."
    if a[3] != b[3]:
        return f"Same Severe and High exposure; lowest average risk ({a[3]:.2f} vs {b[3]:.2f})."
    if a[4] != b[4]:
        return (
            "Same weather risk; shortest travel time "
            f"({_format_duration(a[4])} vs {_format_duration(b[4])})."
        )
    return "Tied with the next option on every criterion; listed first by the routing provider."


def _format_duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"
