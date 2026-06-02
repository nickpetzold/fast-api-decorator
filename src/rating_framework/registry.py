"""Internal registry of the rating function exposed by a model package.

A rating model package decorates exactly one function with ``@rate_endpoint``.
The decorator records it here; :func:`rating_framework.create_app` later reads
it back to build the FastAPI app. This indirection is what lets a model author
simply *decorate* a function while the platform team owns app construction.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import BaseModel

from .exceptions import RatingFrameworkError


@dataclass(frozen=True)
class RegisteredRateFunction:
    """Everything the framework needs to serve a rating function."""

    func: Callable[..., Any]
    path: str
    request_model: type[BaseModel]
    response_model: type[BaseModel]
    name: str
    version: str
    description: str
    tags: list[str] = field(default_factory=list)

    @property
    def is_async(self) -> bool:
        return inspect.iscoroutinefunction(self.func)


class _Registry:
    """Process-wide holder for the single registered rating function."""

    def __init__(self) -> None:
        self._rate_function: RegisteredRateFunction | None = None

    def register(self, rate_function: RegisteredRateFunction) -> None:
        if self._rate_function is not None:
            existing = self._rate_function.func
            raise RatingFrameworkError(
                "A rating function is already registered "
                f"('{existing.__module__}.{existing.__qualname__}'). "
                "A rating model package must expose exactly one @rate_endpoint "
                f"function, but '{rate_function.func.__qualname__}' was also "
                "decorated."
            )
        self._rate_function = rate_function

    @property
    def rate_function(self) -> RegisteredRateFunction:
        if self._rate_function is None:
            raise RatingFrameworkError(
                "No rating function has been registered. Make sure your model "
                "module decorates a function with @rate_endpoint and that the "
                "module has been imported before create_app() is called."
            )
        return self._rate_function

    @property
    def is_registered(self) -> bool:
        return self._rate_function is not None

    def clear(self) -> None:
        """Reset the registry. Primarily for tests."""
        self._rate_function = None


# The single shared registry instance.
registry = _Registry()
