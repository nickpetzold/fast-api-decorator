# rating-framework

A small, team-owned framework that turns a single decorated `rate` function into
a fully-featured, standardized FastAPI application.

The goal: let less-technical model authors (e.g. actuaries) ship a **rating model
package** without ever touching FastAPI, uvicorn, routing, logging, or docs. The
platform team owns all of that centrally, here.

## What a model author writes

A rating model package is just Pydantic models plus one decorated function:

```python
from pydantic import BaseModel, Field
from rating_framework import rate_endpoint, RatingError

class QuoteRequest(BaseModel):
    driver_age: int = Field(..., ge=16, le=100)
    vehicle_value: float = Field(..., gt=0)

class QuoteResponse(BaseModel):
    annual_premium: float

@rate_endpoint(path="/rate", name="Auto Rating")
def rate(request: QuoteRequest) -> QuoteResponse:
    """Rate a motor risk."""
    if request.vehicle_value > 1_000_000:
        raise RatingError("Value too high to rate online.", code="value_too_high")
    return QuoteResponse(annual_premium=request.vehicle_value * 0.03)
```

That's the **entire** author-facing surface. No `FastAPI()`, no `uvicorn`, no
route definitions. See [`examples/auto_rating/model.py`](examples/auto_rating/model.py).

## What the framework provides automatically

For every rating model, the framework gives you a standardized app with:

- **The `rate` endpoint** (`POST /rate` by default) wired to your function, with
  request validation and response serialization driven by your Pydantic models.
- **Auto-generated OpenAPI docs** at `/docs`, titled from your model metadata.
- **`GET /health`** and **`GET /info`** system routes.
- **Structured logging** with a per-request correlation id (`x-request-id`),
  attached automatically to any log line — including ones from inside `rate`.
- **Standardized error handling**: raise `RatingError` for controlled,
  caller-facing errors; any unexpected exception becomes a safe `500` without
  leaking internals.
- Sync `rate` functions run in a threadpool so they can't block the event loop;
  `async def rate` is also supported.

All of this lives in `rating_framework` and is controlled centrally by the
platform team. Changing logging format, adding auth, etc. is a one-place change
that every rating model inherits.

## Versioning is a deployment concern

A model author does **not** declare a version anywhere in code. Each rating
model is one repository, so a commit *is* a model version. On deploy, that
commit is served as a named container-app revision (named with its version),
and the version appears in the revision's fully-qualified domain name. A
running app therefore *is* a specific version and serves a single `/rate`
endpoint — it never asserts its own version number.

## How a model is served

The framework owns the entrypoint — there is no `main.py` in a model package.
Point it at your model module and run:

```bash
RATING_MODEL_MODULE=auto_rating.model rate-serve --port 8000
```

`rate-serve` discovers the model, builds the standardized app, and serves it with
uvicorn (supports `--reload`, `--workers`, `--host`, `--port`).

Equivalent direct uvicorn invocation:

```bash
RATING_MODEL_MODULE=auto_rating.model uvicorn rating_framework.asgi:get_app --factory
```

### Discovery options

The model module is located via, in order:

1. The `RATING_MODEL_MODULE` environment variable (e.g. `auto_rating.model`).
2. A `rating_models` packaging entry point declared by the model package:

   ```toml
   [project.entry-points.rating_models]
   model = "auto_rating.model"
   ```

   With this declared, an installed model is discoverable with a bare
   `rate-serve`.

## Architecture

| Concern | Where it lives | Owner |
| --- | --- | --- |
| `@rate_endpoint` decorator | `decorator.py` | platform |
| Registry of the rate function | `registry.py` | platform |
| App assembly (`create_app`) | `app.py` | platform |
| Logging + request ids | `logging.py` | platform |
| Discovery + CLI/ASGI entrypoint | `discovery.py`, `cli.py`, `asgi.py` | platform |
| Pydantic models + `rate` logic | the model package | **model author** |

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```
