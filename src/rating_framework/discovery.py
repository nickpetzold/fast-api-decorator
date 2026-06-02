"""Locating and importing a rating model package.

Because the platform team owns the entrypoint, the framework -- not the model
author -- is responsible for finding the model code and importing it (which
triggers the ``@rate_endpoint`` registration). Two mechanisms are supported,
checked in order:

1. The ``RATING_MODEL_MODULE`` environment variable, naming a module to import
   (e.g. ``RATING_MODEL_MODULE=auto_rating.model``). Simplest for containers.
2. A packaging entry point in the ``rating_models`` group, declared by the model
   package in its ``pyproject.toml``::

       [project.entry-points.rating_models]
       model = "auto_rating.model"

   This lets a model become discoverable just by being installed.
"""

from __future__ import annotations

import importlib
import os
from importlib.metadata import entry_points

from .exceptions import RatingFrameworkError
from .logging import get_logger
from .registry import registry

logger = get_logger("discovery")

ENV_VAR = "RATING_MODEL_MODULE"
ENTRY_POINT_GROUP = "rating_models"


def discover_rating_model() -> None:
    """Import the model package so its ``@rate_endpoint`` function registers.

    No-op if a rating function is already registered (e.g. the module was
    imported directly).
    """
    if registry.is_registered:
        return

    module_name = os.environ.get(ENV_VAR)
    if module_name:
        logger.info("importing rating model from %s=%s", ENV_VAR, module_name)
        _import_module(module_name)
        return

    eps = entry_points(group=ENTRY_POINT_GROUP)
    loaded = list(eps)
    if loaded:
        for ep in loaded:
            logger.info("loading rating model from entry point %r -> %s", ep.name, ep.value)
            ep.load()
        return

    raise RatingFrameworkError(
        "Could not find a rating model to serve. Either set the "
        f"{ENV_VAR} environment variable to your model module "
        "(e.g. 'auto_rating.model'), or declare a 'rating_models' entry point "
        "in your package's pyproject.toml."
    )


def _import_module(module_name: str) -> None:
    try:
        importlib.import_module(module_name)
    except ImportError as exc:
        raise RatingFrameworkError(
            f"Could not import rating model module '{module_name}': {exc}. "
            "Check that the module name is correct and the package is installed."
        ) from exc
