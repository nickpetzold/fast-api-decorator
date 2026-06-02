"""ASGI entrypoint for serving a rating model.

This enables the standard uvicorn invocation::

    RATING_MODEL_MODULE=auto_rating.model uvicorn rating_framework.asgi:get_app --factory

The ``rate-serve`` CLI is a thin wrapper around the same machinery.
"""

from __future__ import annotations

from fastapi import FastAPI

from .app import create_app
from .discovery import discover_rating_model


def get_app() -> FastAPI:
    """Discover the rating model, then build and return the FastAPI app."""
    discover_rating_model()
    return create_app()
