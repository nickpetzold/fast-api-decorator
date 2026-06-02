"""The ``rate-serve`` command -- how a rating model gets run in any environment.

A model author (or a deployment) runs::

    RATING_MODEL_MODULE=auto_rating.model rate-serve

and the framework discovers the model, builds the standardized app, and serves
it with uvicorn. No ``main.py``, no ``FastAPI()``, no uvicorn boilerplate in the
model package.
"""

from __future__ import annotations

import argparse
import os

import uvicorn

from .logging import configure_logging, get_logger

logger = get_logger("cli")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="rate-serve",
        description="Serve a rating model as a standardized FastAPI app.",
    )
    parser.add_argument(
        "--host", default=os.environ.get("RATING_HOST", "0.0.0.0"),
        help="Host interface to bind (default: 0.0.0.0).",
    )
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("RATING_PORT", "8000")),
        help="Port to bind (default: 8000).",
    )
    parser.add_argument(
        "--log-level", default=os.environ.get("RATING_LOG_LEVEL", "info"),
        help="Log level (default: info).",
    )
    parser.add_argument(
        "--reload", action="store_true",
        help="Enable auto-reload for local development.",
    )
    parser.add_argument(
        "--workers", type=int, default=None,
        help="Number of worker processes.",
    )
    args = parser.parse_args(argv)

    configure_logging(args.log_level.upper())

    # uvicorn needs an import string (not an app object) to support reload/workers,
    # so we always point it at the ASGI factory and let discovery run there.
    uvicorn.run(
        "rating_framework.asgi:get_app",
        factory=True,
        host=args.host,
        port=args.port,
        log_level=args.log_level,
        reload=args.reload,
        workers=args.workers,
    )


if __name__ == "__main__":  # pragma: no cover
    main()
