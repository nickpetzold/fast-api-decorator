"""rating_framework -- serve rating models as standardized FastAPI apps.

A rating model package exposes a single function ``rate`` decorated with
:func:`rate_endpoint`. The platform-owned framework takes care of building the
FastAPI app, routing, logging, error handling, documentation and serving.

Model-author surface::

    from rating_framework import rate_endpoint, RatingError, get_logger

    @rate_endpoint(path="/rate")
    def rate(request: QuoteRequest) -> QuoteResponse:
        ...

Platform/runtime surface::

    from rating_framework import create_app  # build the FastAPI app
"""

from __future__ import annotations

from .app import create_app
from .decorator import rate_endpoint
from .discovery import discover_rating_model
from .exceptions import RatingError, RatingFrameworkError
from .logging import get_logger
from .registry import registry

__all__ = [
    "rate_endpoint",
    "create_app",
    "discover_rating_model",
    "RatingError",
    "RatingFrameworkError",
    "get_logger",
    "registry",
]

__version__ = "0.1.0"
