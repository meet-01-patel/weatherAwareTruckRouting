"""Domain errors raised by the services. The API layer maps them to HTTP responses."""


class ServiceError(Exception):
    """Base class for errors the API should report to the client."""


class LocationNotFoundError(ServiceError):
    """An address could not be geocoded."""


class NoRouteError(ServiceError):
    """The routing provider found no drivable route between the points."""


class UpstreamServiceError(ServiceError):
    """A third-party API failed or returned data we cannot use."""

    def __init__(self, service: str, message: str):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message
