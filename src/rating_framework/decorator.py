"""The ``@rate_endpoint`` decorator -- the entire surface a model author touches.

Decorating a function does three things:

1. Validates that the function has the shape the framework requires (exactly one
   parameter annotated with a Pydantic model, and a Pydantic return type).
2. Extracts the request/response models and metadata.
3. Registers it so :func:`rating_framework.create_app` can serve it.

The function itself is returned unchanged, so it stays directly callable and
unit-testable without any HTTP layer involved.
"""

from __future__ import annotations

from typing import Any, Callable, get_type_hints

from pydantic import BaseModel

from .exceptions import RatingFrameworkError
from .registry import RegisteredRateFunction, registry


def _is_pydantic_model(annotation: Any) -> bool:
    return isinstance(annotation, type) and issubclass(annotation, BaseModel)


def _introspect(func: Callable[..., Any]) -> tuple[type[BaseModel], type[BaseModel]]:
    """Resolve and validate the request/response Pydantic models of ``func``."""
    import inspect

    signature = inspect.signature(func)
    params = [p for p in signature.parameters.values() if p.name != "self"]

    if len(params) != 1:
        raise RatingFrameworkError(
            f"The rating function '{func.__qualname__}' must accept exactly one "
            "parameter -- the request model -- but it declares "
            f"{len(params)}. Expected e.g. `def rate(request: QuoteRequest) -> "
            "QuoteResponse: ...`."
        )

    try:
        hints = get_type_hints(func)
    except Exception as exc:  # pragma: no cover - defensive
        raise RatingFrameworkError(
            f"Could not resolve the type annotations of '{func.__qualname__}': "
            f"{exc}. Make sure both the parameter and return type are annotated "
            "with importable Pydantic models."
        ) from exc

    param_name = params[0].name
    request_model = hints.get(param_name)
    response_model = hints.get("return")

    if not _is_pydantic_model(request_model):
        raise RatingFrameworkError(
            f"The parameter '{param_name}' of '{func.__qualname__}' must be "
            "annotated with a Pydantic BaseModel subclass (your request model), "
            f"but got {request_model!r}."
        )

    if not _is_pydantic_model(response_model):
        raise RatingFrameworkError(
            f"The rating function '{func.__qualname__}' must declare a return "
            "type that is a Pydantic BaseModel subclass (your response model), "
            f"but got {response_model!r}."
        )

    return request_model, response_model


def rate_endpoint(
    _func: Callable[..., Any] | None = None,
    *,
    path: str = "/rate",
    name: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
) -> Callable[..., Any]:
    """Expose a rating function as a standardized HTTP endpoint.

    Usage::

        @rate_endpoint(path="/rate", name="Auto Rating")
        def rate(request: QuoteRequest) -> QuoteResponse:
            ...

    Args:
        path: URL path the rating endpoint is served on. Defaults to ``/rate``.
        name: Human-friendly model name (used in docs/metadata). Defaults to the
            top-level package name of the decorated function.
        description: Short description. Defaults to the function's docstring.
        tags: Optional OpenAPI tags for the endpoint.

    Note: a model's *version* is intentionally not declared here. A deployed
    model is a specific container-app revision (named with its version), so the
    running code never asserts its own version.

    The decorated function is returned unchanged so it remains directly callable.
    """

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        request_model, response_model = _introspect(func)

        resolved_name = name or func.__module__.split(".", 1)[0].replace("_", " ").title()
        resolved_description = description or (func.__doc__ or "").strip() or (
            f"{resolved_name} rating model."
        )

        registry.register(
            RegisteredRateFunction(
                func=func,
                path=path,
                request_model=request_model,
                response_model=response_model,
                name=resolved_name,
                description=resolved_description,
                tags=list(tags) if tags else [],
            )
        )
        return func

    # Support both @rate_endpoint and @rate_endpoint(...).
    if _func is not None:
        return decorator(_func)
    return decorator
