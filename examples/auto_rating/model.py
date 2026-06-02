"""A toy motor insurance rating model.

The whole job of a model author is:
  1. Describe the request and response with Pydantic models.
  2. Write the `rate` function.
  3. Decorate it with `@rate_endpoint`.

Everything else -- the HTTP endpoint, validation, docs, logging, health checks,
error handling -- is provided by the framework.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from rating_framework import RatingError, get_logger, rate_endpoint

log = get_logger("auto_rating")


class CoverLevel(str, Enum):
    third_party = "third_party"
    comprehensive = "comprehensive"


class QuoteRequest(BaseModel):
    driver_age: int = Field(..., ge=16, le=100, description="Age of the main driver in years.")
    vehicle_value: float = Field(..., gt=0, description="Insured value of the vehicle.")
    vehicle_age: int = Field(..., ge=0, le=100, description="Age of the vehicle in years.")
    annual_mileage: int = Field(..., ge=0, description="Estimated annual mileage.")
    cover_level: CoverLevel = CoverLevel.comprehensive
    prior_claims: int = Field(0, ge=0, description="Number of at-fault claims in the last 5 years.")


class QuoteResponse(BaseModel):
    annual_premium: float = Field(..., description="Total annual premium.")
    base_premium: float
    loadings: dict[str, float] = Field(default_factory=dict, description="Applied rating loadings.")
    currency: str = "GBP"


def _age_loading(driver_age: int) -> float:
    if driver_age < 25:
        return 0.50
    if driver_age >= 70:
        return 0.25
    return 0.0


@rate_endpoint(
    path="/rate",
    name="Auto Rating",
    version="1.0.0",
    tags=["motor"],
)
def rate(request: QuoteRequest) -> QuoteResponse:
    """Rate a motor insurance risk and return an annual premium."""
    if request.vehicle_age > 25:
        raise RatingError(
            "Vehicles older than 25 years cannot be rated online.",
            status_code=422,
            code="vehicle_too_old",
        )

    base = request.vehicle_value * 0.03
    if request.cover_level is CoverLevel.third_party:
        base *= 0.6

    loadings = {
        "age": _age_loading(request.driver_age),
        "claims": 0.15 * request.prior_claims,
        "mileage": 0.10 if request.annual_mileage > 15_000 else 0.0,
    }

    premium = base * (1 + sum(loadings.values()))
    log.info("rated quote base=%.2f premium=%.2f", base, premium)

    return QuoteResponse(
        annual_premium=round(premium, 2),
        base_premium=round(base, 2),
        loadings={k: v for k, v in loadings.items() if v},
    )
