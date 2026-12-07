class PlannerError(Exception):
    """Base class; `status` is the HTTP status the API should answer with."""

    status = 400


class UpstreamError(PlannerError):
    """A third-party API (routing / weather / geocoding) failed or was rate limited."""

    status = 502


class NoRouteError(PlannerError):
    """The routing API could not connect origin and destination."""

    status = 422
