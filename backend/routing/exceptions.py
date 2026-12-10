"""Map service-layer errors onto HTTP responses."""

import logging

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler

from .services.errors import LocationNotFoundError, NoRouteError, UpstreamServiceError

logger = logging.getLogger(__name__)


class LocationNotFound(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Location not found."
    default_code = "location_not_found"


class NoRouteFound(APIException):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_detail = "No drivable route found."
    default_code = "no_route"


class UpstreamUnavailable(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "A third-party service is unavailable."
    default_code = "upstream_error"


def api_exception_handler(exc, context):
    if isinstance(exc, LocationNotFoundError):
        exc = LocationNotFound(str(exc))
    elif isinstance(exc, NoRouteError):
        exc = NoRouteFound(str(exc))
    elif isinstance(exc, UpstreamServiceError):
        logger.warning("Upstream failure: %s", exc)
        exc = UpstreamUnavailable(f"{exc.service} is unavailable ({exc.message}). Please try again shortly.")

    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict) and "detail" in response.data:
        response.data["code"] = exc.get_codes()
    return response
