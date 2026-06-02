"""Tests for the rating framework, exercised through a freshly defined model."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from rating_framework import create_app, rate_endpoint
from rating_framework.exceptions import RatingError, RatingFrameworkError
from rating_framework.registry import registry


@pytest.fixture(autouse=True)
def clean_registry():
    """Each test gets a clean registry so it can register its own model."""
    registry.clear()
    yield
    registry.clear()


# --- shared models for the happy-path tests ------------------------------------


class Req(BaseModel):
    amount: float
    risky: bool = False


class Resp(BaseModel):
    premium: float


def _client() -> TestClient:
    return TestClient(create_app())


# --- decorator / registration --------------------------------------------------


def test_decorator_registers_and_returns_function_unchanged():
    @rate_endpoint(path="/rate")
    def rate(request: Req) -> Resp:
        return Resp(premium=request.amount * 2)

    # Function is still directly callable.
    assert rate(Req(amount=10)).premium == 20
    assert registry.is_registered
    assert registry.rate_function.path == "/rate"
    assert registry.rate_function.request_model is Req
    assert registry.rate_function.response_model is Resp


def test_duplicate_registration_raises():
    @rate_endpoint()
    def rate(request: Req) -> Resp:
        return Resp(premium=request.amount)

    with pytest.raises(RatingFrameworkError, match="already registered"):

        @rate_endpoint()
        def rate_again(request: Req) -> Resp:
            return Resp(premium=request.amount)


def test_bad_signature_too_many_params_raises():
    with pytest.raises(RatingFrameworkError, match="exactly one parameter"):

        @rate_endpoint()
        def rate(a: Req, b: Req) -> Resp:  # noqa: ARG001
            return Resp(premium=0)


def test_non_pydantic_request_raises():
    with pytest.raises(RatingFrameworkError, match="request model"):

        @rate_endpoint()
        def rate(request: dict) -> Resp:  # type: ignore[type-var]
            return Resp(premium=0)


def test_non_pydantic_return_raises():
    with pytest.raises(RatingFrameworkError, match="return type"):

        @rate_endpoint()
        def rate(request: Req) -> dict:  # type: ignore[type-var]
            return {}


def test_create_app_without_registration_raises():
    with pytest.raises(RatingFrameworkError, match="No rating function"):
        create_app()


# --- HTTP behaviour ------------------------------------------------------------


def test_rate_endpoint_serves_function():
    @rate_endpoint(path="/rate")
    def rate(request: Req) -> Resp:
        return Resp(premium=request.amount * 3)

    resp = _client().post("/rate", json={"amount": 100})
    assert resp.status_code == 200
    assert resp.json() == {"premium": 300.0}
    assert "x-request-id" in resp.headers


def test_validation_error_returns_422():
    @rate_endpoint()
    def rate(request: Req) -> Resp:
        return Resp(premium=request.amount)

    # `amount` is required and must be a float.
    resp = _client().post("/rate", json={"amount": "not-a-number"})
    assert resp.status_code == 422


def test_rating_error_is_translated_to_standard_body():
    @rate_endpoint()
    def rate(request: Req) -> Resp:
        if request.risky:
            raise RatingError("too risky", status_code=422, code="too_risky")
        return Resp(premium=request.amount)

    resp = _client().post("/rate", json={"amount": 10, "risky": True})
    assert resp.status_code == 422
    assert resp.json() == {"error": {"code": "too_risky", "message": "too risky"}}


def test_unexpected_error_returns_standard_500():
    @rate_endpoint()
    def rate(request: Req) -> Resp:
        raise ValueError("boom")

    # raise_server_exceptions=False so the handler runs instead of re-raising.
    client = TestClient(create_app(), raise_server_exceptions=False)
    resp = client.post("/rate", json={"amount": 10})
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "internal_error"


def test_async_rate_function_is_supported():
    @rate_endpoint()
    async def rate(request: Req) -> Resp:
        return Resp(premium=request.amount + 1)

    resp = _client().post("/rate", json={"amount": 41})
    assert resp.json() == {"premium": 42.0}


def test_health_and_info_routes():
    @rate_endpoint(path="/rate", name="My Model", version="2.3.4", tags=["x"])
    def rate(request: Req) -> Resp:
        return Resp(premium=request.amount)

    client = _client()

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "model": "My Model", "version": "2.3.4"}

    info = client.get("/info")
    assert info.status_code == 200
    body = info.json()
    assert body["name"] == "My Model"
    assert body["version"] == "2.3.4"
    assert body["rate_path"] == "/rate"
    assert body["tags"] == ["x"]


def test_openapi_uses_model_metadata():
    @rate_endpoint(name="Auto", version="9.9.9")
    def rate(request: Req) -> Resp:
        return Resp(premium=request.amount)

    schema = _client().get("/openapi.json").json()
    assert schema["info"]["title"] == "Auto rating model"
    assert schema["info"]["version"] == "9.9.9"


# --- the bundled example -------------------------------------------------------


def test_example_auto_rating_model_end_to_end():
    import auto_rating.model  # noqa: F401  (import triggers registration)

    client = _client()
    resp = client.post(
        "/rate",
        json={
            "driver_age": 20,
            "vehicle_value": 10000,
            "vehicle_age": 3,
            "annual_mileage": 20000,
            "cover_level": "comprehensive",
            "prior_claims": 1,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    # base = 10000 * 0.03 = 300; loadings: age .5 (under 25) + claims .15 + mileage .1 = .75
    assert body["base_premium"] == 300.0
    assert body["annual_premium"] == pytest.approx(525.0)

    # Vehicle too old -> controlled RatingError.
    old = client.post(
        "/rate",
        json={
            "driver_age": 40,
            "vehicle_value": 5000,
            "vehicle_age": 30,
            "annual_mileage": 5000,
        },
    )
    assert old.status_code == 422
    assert old.json()["error"]["code"] == "vehicle_too_old"
