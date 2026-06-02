"""Standardized logging for every rating model app.

The platform team owns this so that every deployed rating model logs in the
same shape, with a per-request correlation id automatically attached. Model
authors get a ready-to-use logger via :func:`get_logger` and never have to
configure anything.
"""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar

# Holds the correlation id for the request currently being handled. It is set
# by the logging middleware (see ``app.py``) and read by the logging filter, so
# that any log line emitted while handling a request is tagged with its id --
# including logs emitted from inside a model author's ``rate`` function.
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

LOGGER_NAMESPACE = "rating_framework"

_configured = False


class _RequestIdFilter(logging.Filter):
    """Injects the current request id onto every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def configure_logging(level: str | int = "INFO") -> None:
    """Configure framework logging. Idempotent; safe to call more than once."""
    global _configured
    if _configured:
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)-8s [%(request_id)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    handler.addFilter(_RequestIdFilter())

    logger = logging.getLogger(LOGGER_NAMESPACE)
    logger.handlers = [handler]
    logger.setLevel(level)
    # Don't double-log through the root logger.
    logger.propagate = False

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger for use inside the framework or a model.

    Model authors can do::

        from rating_framework import get_logger
        log = get_logger("auto_rating")
        log.info("rated quote premium=%.2f", premium)

    and the line will be emitted in the standard format with the request id.
    """
    return logging.getLogger(f"{LOGGER_NAMESPACE}.{name}")
