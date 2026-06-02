"""Exceptions used across the rating framework.

There are two distinct kinds of error here:

``RatingFrameworkError``
    A *misconfiguration* of the framework itself (e.g. a ``rate`` function with
    the wrong signature, or two functions decorated in one package). These are
    bugs in how a rating model package is wired up and are surfaced loudly at
    import/startup time so they never reach production silently.

``RatingError``
    A *controlled, expected* error that a rating model raises on purpose to
    return a clean error response to the caller (e.g. "vehicle category not
    supported"). The framework turns these into a standardized JSON error body
    with the status code the model chose.
"""

from __future__ import annotations

from typing import Any


class RatingFrameworkError(Exception):
    """Raised when a rating model package is wired up incorrectly."""


class RatingError(Exception):
    """Raise this from inside a ``rate`` function to return a controlled error.

    Example::

        from rating_framework import RatingError

        @rate_endpoint()
        def rate(request: QuoteRequest) -> QuoteResponse:
            if request.vehicle_age > 25:
                raise RatingError(
                    "Vehicles older than 25 years cannot be rated online.",
                    status_code=422,
                    code="vehicle_too_old",
                )
            ...
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 422,
        code: str = "rating_error",
        details: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details
