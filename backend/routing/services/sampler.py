"""Checkpoint sampling along a route polyline, with an ETA for each checkpoint."""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import accumulate

from .geo import METERS_PER_MILE, Coord, cumulative_miles, interpolate

ALLOWED_INTERVALS_MILES = (10, 25, 50)


@dataclass(frozen=True)
class RouteProfile:
    """A polyline with cumulative distance (miles) and travel time (seconds) at every vertex."""

    coords: tuple[Coord, ...]
    cum_miles: tuple[float, ...]
    cum_seconds: tuple[float, ...]

    @property
    def distance_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def duration_seconds(self) -> float:
        return self.cum_seconds[-1]

    def _locate(self, miles: float) -> tuple[int, float]:
        """Segment index and fraction along it for a distance from the start."""
        miles = min(max(miles, 0.0), self.distance_miles)
        i = min(bisect_right(self.cum_miles, miles) - 1, len(self.coords) - 2)
        length = self.cum_miles[i + 1] - self.cum_miles[i]
        t = (miles - self.cum_miles[i]) / length if length > 0 else 0.0
        return i, t

    def point_at(self, miles: float) -> Coord:
        i, t = self._locate(miles)
        return interpolate(self.coords[i], self.coords[i + 1], t)

    def seconds_at(self, miles: float) -> float:
        i, t = self._locate(miles)
        return self.cum_seconds[i] + (self.cum_seconds[i + 1] - self.cum_seconds[i]) * t

    def slice(self, start_miles: float, end_miles: float) -> list[Coord]:
        """The part of the line between two distances, including interpolated end points."""
        inner = [
            c for c, m in zip(self.coords, self.cum_miles) if start_miles < m < end_miles
        ]
        return [self.point_at(start_miles), *inner, self.point_at(end_miles)]

    def resample(self, step_miles: float) -> list[Coord]:
        """Points every ``step_miles`` from the start, always ending at the last vertex."""
        marks = _marks(self.distance_miles, step_miles)
        return [self.point_at(m) for m in marks]


def build_profile(
    coords: Sequence[Coord],
    *,
    distance_meters: float | None = None,
    duration_seconds: float = 0.0,
    segment_durations: Sequence[float] | None = None,
) -> RouteProfile:
    """Build a route profile from provider geometry.

    * Distances use haversine, scaled so the total matches the provider's
      reported distance (which is what the route card shows).
    * Times use the provider's per-segment duration annotations when they line
      up with the geometry (capturing slow city stretches vs fast interstates),
      scaled to the reported total. Otherwise time is spread proportionally
      to distance.
    """
    if len(coords) == 0:
        raise ValueError("A route needs at least one coordinate.")
    if len(coords) == 1:
        coords = [coords[0], coords[0]]

    miles = cumulative_miles(coords)
    raw_total = miles[-1]
    if distance_meters and raw_total > 0:
        scale = (distance_meters / METERS_PER_MILE) / raw_total
        miles = [m * scale for m in miles]
    total_miles = miles[-1]

    if segment_durations is not None and len(segment_durations) == len(coords) - 1:
        seconds = [0.0, *accumulate(max(float(d), 0.0) for d in segment_durations)]
        annotated_total = seconds[-1]
        if duration_seconds and annotated_total > 0:
            seconds = [s * duration_seconds / annotated_total for s in seconds]
    elif total_miles > 0:
        seconds = [duration_seconds * m / total_miles for m in miles]
    else:
        seconds = [0.0] * len(coords)

    return RouteProfile(tuple(coords), tuple(miles), tuple(seconds))


@dataclass(frozen=True)
class Checkpoint:
    index: int
    lon: float
    lat: float
    distance_miles: float
    eta: datetime
    # The stretch of road this checkpoint's weather stands for: from the midpoint
    # with the previous checkpoint to the midpoint with the next one.
    segment_start_miles: float
    segment_end_miles: float

    @property
    def segment_miles(self) -> float:
        return self.segment_end_miles - self.segment_start_miles


def sample_checkpoints(profile: RouteProfile, interval_miles: float, departure: datetime) -> list[Checkpoint]:
    """Checkpoints at 0, N, 2N, … miles plus the destination, each with its ETA.

    The segments the checkpoints own add up exactly to the route distance, so
    the risk mileage in the route summary always sums to the trip length.
    """
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive")
    total = profile.distance_miles
    marks = _marks(total, interval_miles)
    boundaries = [0.0, *((a + b) / 2 for a, b in zip(marks, marks[1:])), total]

    checkpoints = []
    for i, miles in enumerate(marks):
        lon, lat = profile.point_at(miles)
        checkpoints.append(
            Checkpoint(
                index=i,
                lon=lon,
                lat=lat,
                distance_miles=miles,
                eta=departure + timedelta(seconds=profile.seconds_at(miles)),
                segment_start_miles=boundaries[i],
                segment_end_miles=boundaries[i + 1],
            )
        )
    return checkpoints


def _marks(total: float, step: float) -> list[float]:
    """0, step, 2·step, … strictly below ``total``, then ``total`` itself."""
    count = int(total // step) + 1
    marks = [k * step for k in range(count) if k * step < total - 1e-9]
    marks.append(total)
    return marks if total > 0 else [0.0]
