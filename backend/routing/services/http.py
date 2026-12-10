"""Shared HTTP plumbing for the third-party APIs (Mapbox, OSRM, Photon, Open-Meteo)."""

import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar

import httpx
from django.conf import settings

from .errors import UpstreamServiceError

T = TypeVar("T")

# Generic client name: no personal or project-identifying details go upstream.
USER_AGENT = "weather-aware-truck-routing/1.0"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def use_mapbox() -> bool:
    """Mapbox serves directions + geocoding when a token is configured, unless forced to OSRM."""
    return bool(settings.MAPBOX_TOKEN) and settings.ROUTING_PROVIDER != "osrm"


def routing_provider_name() -> str:
    return "mapbox" if use_mapbox() else "osrm"


def async_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=settings.HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    )


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Run a service coroutine from a synchronous Django view."""
    return asyncio.run(coro)


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any],
    service: str,
    retries: int = 1,
    error_json_statuses: frozenset[int] = frozenset(),
) -> Any:
    """GET ``url`` and return the decoded JSON body.

    Retries once on timeouts, 429 and 5xx. Statuses in ``error_json_statuses``
    return their JSON body instead of raising, for APIs that report domain
    errors (e.g. "NoRoute") as 4xx JSON. Error messages never include the URL,
    so access tokens in query strings cannot leak into logs or responses.
    """
    for attempt in range(retries + 1):
        is_last = attempt == retries
        try:
            response = await client.get(url, params=params)
        except httpx.HTTPError as exc:
            if not is_last:
                await _backoff(attempt)
                continue
            raise UpstreamServiceError(service, f"request failed ({exc.__class__.__name__})") from exc

        if response.status_code in RETRYABLE_STATUS and not is_last:
            await _backoff(attempt)
            continue
        if response.status_code >= 400 and response.status_code not in error_json_statuses:
            raise UpstreamServiceError(service, _error_message(response))
        try:
            return response.json()
        except ValueError as exc:
            raise UpstreamServiceError(service, "returned an invalid JSON response") from exc
    raise AssertionError("unreachable")  # pragma: no cover


async def _backoff(attempt: int) -> None:
    await asyncio.sleep(settings.HTTP_RETRY_BACKOFF_SECONDS * (attempt + 1))


def _error_message(response: httpx.Response) -> str:
    detail = ""
    try:
        body = response.json()
        if isinstance(body, dict):
            detail = str(body.get("reason") or body.get("message") or body.get("error") or "")
    except ValueError:
        pass
    if response.status_code == 429:
        return "rate limit reached, please retry in a minute"
    return f"HTTP {response.status_code}" + (f": {detail}" if detail else "")
