"""Trip analysis pipeline: resolve places → routes → checkpoints → weather → risk → ranking."""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx

from . import directions, geocoding, risk_engine, sampler, weather
from .directions import RouteOption
from .geo import round_coord, simplify
from .geocoding import Place
from .http import async_client
from .risk_engine import RiskAssessment, RouteRiskSummary
from .sampler import Checkpoint, RouteProfile
from .weather import WeatherSample, iso_utc

logger = logging.getLogger(__name__)

CORRIDOR_STEP_MILES = 5.0
DISPLAY_SIMPLIFY_TOLERANCE_DEG = 0.0002  # ~20 m: invisible on the map, much smaller payload
ROUTE_LETTERS = "ABCDEFGH"


@dataclass(frozen=True)
class EvaluatedRoute:
    option: RouteOption
    profile: RouteProfile
    checkpoints: list[Checkpoint]
    samples: list[WeatherSample]
    assessments: list[RiskAssessment]
    summary: RouteRiskSummary


async def analyze_trip(
    *,
    origin: str | Place,
    destination: str | Place,
    departure: datetime,
    load_lbs: float,
    interval_miles: int,
) -> dict:
    started = time.perf_counter()
    async with async_client() as client:
        origin_place, destination_place = await asyncio.gather(
            _resolve(client, origin), _resolve(client, destination)
        )
        options = await directions.fetch_routes(client, origin_place.coord, destination_place.coord)

        profiles = [
            sampler.build_profile(
                option.coords,
                distance_meters=option.distance_meters,
                duration_seconds=option.duration_seconds,
                segment_durations=option.segment_durations,
            )
            for option in options
        ]
        checkpoint_sets = [sampler.sample_checkpoints(p, interval_miles, departure) for p in profiles]
        all_checkpoints = [cp for cps in checkpoint_sets for cp in cps]
        last_eta = max(cp.eta for cp in all_checkpoints)
        forecasts = await weather.fetch_forecasts(
            client,
            [(cp.lat, cp.lon) for cp in all_checkpoints],
            *weather.forecast_window(departure, last_eta),
        )

    evaluated = []
    cursor = 0
    for option, profile, checkpoints in zip(options, profiles, checkpoint_sets):
        route_forecasts = forecasts[cursor : cursor + len(checkpoints)]
        cursor += len(checkpoints)
        evaluated.append(_evaluate(option, profile, checkpoints, route_forecasts, load_lbs))

    order = risk_engine.rank_routes([route.summary for route in evaluated])
    best, runner_up = order[0], (order[1] if len(order) > 1 else None)
    reason = risk_engine.explain_recommendation(
        evaluated[best].summary, evaluated[runner_up].summary if runner_up is not None else None
    )

    routes = []
    for rank, index in enumerate(order, start=1):
        routes.append(
            _route_payload(
                evaluated[index],
                route_id=f"route-{ROUTE_LETTERS[index].lower()}",
                name=f"Route {ROUTE_LETTERS[index]}",
                rank=rank,
                recommended=rank == 1,
                ranking_reason=reason if rank == 1 else None,
                departure=departure,
            )
        )

    logger.info(
        "Analyzed %d routes / %d checkpoints in %.2fs",
        len(routes),
        len(all_checkpoints),
        time.perf_counter() - started,
    )
    return {
        "origin": origin_place.to_dict(),
        "destination": destination_place.to_dict(),
        "departure_time": iso_utc(departure),
        "load_weight_lbs": load_lbs,
        "sample_interval_miles": interval_miles,
        "routing_provider": options[0].provider,
        "weather_provider": "open-meteo",
        "routes": routes,
    }


async def _resolve(client: httpx.AsyncClient, value: str | Place) -> Place:
    if isinstance(value, Place):
        return value
    return await geocoding.resolve_place(client, value)


def _evaluate(
    option: RouteOption,
    profile: RouteProfile,
    checkpoints: list[Checkpoint],
    forecasts: list[weather.HourlyForecast],
    load_lbs: float,
) -> EvaluatedRoute:
    samples = [forecast.sample(cp.eta) for forecast, cp in zip(forecasts, checkpoints)]
    assessments = [risk_engine.assess(s.wind_mph, s.rain_in, s.snow_in, load_lbs) for s in samples]
    summary = risk_engine.summarize_route(
        ((cp.segment_miles, a.level) for cp, a in zip(checkpoints, assessments)),
        duration_seconds=profile.duration_seconds,
    )
    return EvaluatedRoute(option, profile, checkpoints, samples, assessments, summary)


def _route_payload(
    route: EvaluatedRoute,
    *,
    route_id: str,
    name: str,
    rank: int,
    recommended: bool,
    ranking_reason: str | None,
    departure: datetime,
) -> dict:
    option, profile = route.option, route.profile
    display = sampler.build_profile(
        simplify(option.coords, DISPLAY_SIMPLIFY_TOLERANCE_DEG), distance_meters=option.distance_meters
    )
    summary = route.summary.to_dict()
    summary["arrival_time"] = iso_utc(departure.astimezone(UTC) + timedelta(seconds=profile.duration_seconds))

    checkpoints = []
    segment_features = []
    for cp, sample, assessment in zip(route.checkpoints, route.samples, route.assessments):
        checkpoints.append(
            {
                "index": cp.index,
                "lat": round(cp.lat, 5),
                "lon": round(cp.lon, 5),
                "distance_miles": round(cp.distance_miles, 1),
                "segment_start_miles": round(cp.segment_start_miles, 2),
                "segment_end_miles": round(cp.segment_end_miles, 2),
                "segment_miles": round(cp.segment_miles, 2),
                "eta": iso_utc(cp.eta),
                "weather": sample.to_dict(),
                "risk": assessment.to_dict(),
            }
        )
        segment_features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        round_coord(c) for c in display.slice(cp.segment_start_miles, cp.segment_end_miles)
                    ],
                },
                "properties": {
                    "route_id": route_id,
                    "checkpoint_index": cp.index,
                    "risk_level": int(assessment.level),
                    "risk_label": assessment.level.label,
                },
            }
        )

    return {
        "id": route_id,
        "name": name,
        "via": option.summary or None,
        "rank": rank,
        "recommended": recommended,
        "ranking_reason": ranking_reason,
        "source": option.source,
        "summary": summary,
        "geometry": {"type": "LineString", "coordinates": [round_coord(c) for c in display.coords]},
        "risk_segments": {"type": "FeatureCollection", "features": segment_features},
        "corridor": [round_coord(c, 4) for c in profile.resample(CORRIDOR_STEP_MILES)],
        "checkpoints": checkpoints,
    }
