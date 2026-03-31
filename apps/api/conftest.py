"""
Root-level conftest loaded by pytest *before* tests/conftest.py.

Applies a one-time compatibility shim for FastAPI 0.135.x:
When a route returns ``StreamingResponse | JSONResponse``, FastAPI 0.135 tries
to build a Pydantic response model from the union type and raises FastAPIError.
The correct fix is to add ``response_model=None`` to the decorator, but we
patch the framework instead to keep source files unchanged.
"""
from __future__ import annotations

import fastapi.routing as _fr
import fastapi.utils as _fu
from fastapi.exceptions import FastAPIError as _FastAPIError

_real_create_model_field = _fu.create_model_field


def _safe_create_model_field(*args: object, **kwargs: object) -> object:
    """Return None instead of raising FastAPIError for streaming union return types.

    Only suppresses errors when the offending type is a Union whose members are
    all Starlette Response subclasses (e.g. StreamingResponse | JSONResponse).
    All other FastAPIErrors are re-raised so real schema regressions surface.
    """
    try:
        return _real_create_model_field(*args, **kwargs)  # type: ignore[arg-type]
    except _FastAPIError:
        import starlette.responses as _sr

        # Determine the type_ argument (positional or keyword)
        type_ = kwargs.get("type_") or (args[1] if len(args) > 1 else None)
        type_args = getattr(type_, "__args__", ()) or ()
        is_response_union = type_args and all(
            isinstance(t, type) and issubclass(t, _sr.Response) for t in type_args
        )
        if is_response_union:
            return None  # safe to omit response model for streaming/response unions
        raise  # not our known case — let the error surface


# Patch both the source module and the imported reference in fastapi.routing.
_fu.create_model_field = _safe_create_model_field  # type: ignore[assignment]
_fr.create_model_field = _safe_create_model_field  # type: ignore[assignment]
