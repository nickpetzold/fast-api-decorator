"""The ``create_app`` factory -- owned entirely by the platform team.

This is where the FastAPI application is assembled: the rate route, logging,
per-request correlation ids, standardized error handling, and the system
routes (``/health`` and ``/info``). Model authors never see or touch any of
this; they just decorate a function.
"""

from __future__ import annotations

import time
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .exceptions import RatingError
from .logging import configure_logging, get_logger, request_id_var
from .registry import RegisteredRateFunction, registry

logger = get_logger("app")

REQUEST_ID_HEADER = "x-request-id"


class HealthResponse(BaseModel):
    status: str = "ok"
    model: str
    version: str


class ModelInfo(BaseModel):
    name: str
    version: str
    description: str
    rate_path: str
    tags: list[str]


def _error_body(code: str, message: str, details: Any | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return body


def create_app(rate_function: RegisteredRateFunction | None = None) -> FastAPI:
    """Build a fully configured FastAPI app for the registered rating model.

    Args:
        rate_function: The registered function to serve. Defaults to whatever was
            registered via ``@rate_endpoint`` (the normal case).
    """
    configure_logging()
    rate_function = rate_function or registry.rate_function

    app = FastAPI(
        title=f"{rate_function.name} rating model",
        version=rate_function.version,
        description=rate_function.description,
    )

    _add_logging_middleware(app)
    _add_exception_handlers(app)
    _add_system_routes(app, rate_function)
    _add_rate_route(app, rate_function)

    logger.info(
        "rating app created model=%r version=%s rate_path=%s",
        rate_function.name,
        rate_function.version,
        rate_function.path,
    )
    return app


def _add_logging_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def logging_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get(REQUEST_ID_HEADER) or uuid4().hex[:12]
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        logger.info("request started method=%s path=%s", request.method, request.url.path)
        try:
            response = await call_next(request)
            duration_ms = (time.perf_counter() - start) * 1000
            response.headers[REQUEST_ID_HEADER] = request_id
            logger.info(
                "request completed status=%s duration_ms=%.1f",
                response.status_code,
                duration_ms,
            )
            return response
        except Exception:
            logger.exception("unhandled error while handling request")
            raise
        finally:
            request_id_var.reset(token)


def _add_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RatingError)
    async def handle_rating_error(request: Request, exc: RatingError):  # type: ignore[no-untyped-def]
        # A controlled, expected error the model chose to raise.
        logger.info("rating error code=%s status=%s: %s", exc.code, exc.status_code, exc.message)
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):  # type: ignore[no-untyped-def]
        # Anything uncaught -> a standardized 500 without leaking internals.
        logger.exception("unexpected error: %s", exc)
        return JSONResponse(
            status_code=500,
            content=_error_body(
                "internal_error",
                "An unexpected error occurred while rating. The incident has "
                "been logged.",
            ),
        )


def _add_system_routes(app: FastAPI, rate_function: RegisteredRateFunction) -> None:
    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(model=rate_function.name, version=rate_function.version)

    @app.get("/info", response_model=ModelInfo, tags=["system"])
    async def info() -> ModelInfo:
        return ModelInfo(
            name=rate_function.name,
            version=rate_function.version,
            description=rate_function.description,
            rate_path=rate_function.path,
            tags=rate_function.tags,
        )


def _add_rate_route(app: FastAPI, rate_function: RegisteredRateFunction) -> None:
    func = rate_function.func
    request_model = rate_function.request_model

    if rate_function.is_async:
        async def rate_route(payload):  # type: ignore[no-untyped-def]
            return await func(payload)
    else:
        async def rate_route(payload):  # type: ignore[no-untyped-def]
            # Run sync model code in a threadpool so it can't block the event loop.
            return await run_in_threadpool(func, payload)

    # Set the annotation to the *actual* request model class so FastAPI parses
    # and validates the request body from it. We assign __annotations__ directly
    # (rather than inline `payload: request_model`) because this module uses
    # `from __future__ import annotations`, which would otherwise stringify the
    # annotation into an unresolvable closure name.
    rate_route.__annotations__ = {
        "payload": request_model,
        "return": rate_function.response_model,
    }

    app.post(
        rate_function.path,
        response_model=rate_function.response_model,
        tags=rate_function.tags or ["rating"],
        summary=f"Run the {rate_function.name} rating model",
    )(rate_route)
