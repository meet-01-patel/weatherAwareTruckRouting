"""Address → coordinates, via Mapbox Geocoding v6 or the free Photon (OSM) geocoder."""

import hashlib
import logging
from dataclasses import dataclass

import httpx
from django.conf import settings
from django.core.cache import cache

from .errors import LocationNotFoundError, UpstreamServiceError
from .geo import Coord
from .http import async_client, get_json, use_mapbox

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float

    @property
    def coord(self) -> Coord:
        return (self.lon, self.lat)

    def to_dict(self) -> dict:
        return {"label": self.label, "lat": round(self.lat, 6), "lon": round(self.lon, 6)}


async def autocomplete(query: str, limit: int = 5) -> list[Place]:
    """Suggestions for an address search box (opens its own HTTP client)."""
    async with async_client() as client:
        return await search_places(client, query, limit=limit)


async def resolve_place(client: httpx.AsyncClient, query: str) -> Place:
    """Best match for a free-text address, or LocationNotFoundError."""
    places = await search_places(client, query, limit=1)
    if not places:
        raise LocationNotFoundError(f"Could not find a location matching '{query}'.")
    return places[0]


async def search_places(client: httpx.AsyncClient, query: str, limit: int = 5) -> list[Place]:
    query = " ".join(query.split())
    if not query:
        return []
    provider = "mapbox" if use_mapbox() else "photon"
    cache_key = "geocode:" + hashlib.sha1(f"{provider}|{limit}|{query.lower()}".encode()).hexdigest()
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    if provider == "mapbox":
        try:
            places = await _mapbox_search(client, query, limit)
        except UpstreamServiceError as exc:
            logger.warning("Mapbox geocoding failed (%s); falling back to Photon", exc.message)
            places = await _photon_search(client, query, limit)
    else:
        places = await _photon_search(client, query, limit)

    cache.set(cache_key, places, settings.GEOCODE_CACHE_SECONDS)
    return places


async def _mapbox_search(client: httpx.AsyncClient, query: str, limit: int) -> list[Place]:
    data = await get_json(
        client,
        f"{settings.MAPBOX_BASE_URL}/search/geocode/v6/forward",
        params={"q": query, "limit": limit, "autocomplete": "true", "access_token": settings.MAPBOX_TOKEN},
        service="Mapbox Geocoding",
    )
    places = []
    for feature in data.get("features") or []:
        try:
            lon, lat = feature["geometry"]["coordinates"][:2]
        except (KeyError, TypeError, ValueError):
            continue
        props = feature.get("properties") or {}
        label = props.get("full_address") or ", ".join(
            part for part in (props.get("name"), props.get("place_formatted")) if part
        )
        places.append(Place(label=label or query, lat=float(lat), lon=float(lon)))
    return places


async def _photon_search(client: httpx.AsyncClient, query: str, limit: int) -> list[Place]:
    data = await get_json(
        client,
        f"{settings.PHOTON_BASE_URL}/api/",
        params={"q": query, "limit": limit, "lang": "en"},
        service="Photon geocoder",
    )
    places = []
    for feature in data.get("features") or []:
        try:
            lon, lat = feature["geometry"]["coordinates"][:2]
        except (KeyError, TypeError, ValueError):
            continue
        places.append(Place(label=_photon_label(feature.get("properties") or {}, query), lat=float(lat), lon=float(lon)))
    return places


def _photon_label(props: dict, fallback: str) -> str:
    street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
    parts = [props.get("name"), street, props.get("city"), props.get("state"), props.get("country")]
    unique: list[str] = []
    for part in parts:
        if part and part not in unique:
            unique.append(part)
    return ", ".join(unique) or fallback
