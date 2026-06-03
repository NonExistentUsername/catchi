from __future__ import annotations

import logging
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


def to_str(value: bytes | str | None) -> str | None:
    """Normalize a Redis return value to ``str`` (decoding bytes); None passes through."""
    if value is None:
        return None
    return value.decode() if isinstance(value, bytes) else value


def load_model(
    raw: bytes | str | None,
    model_cls: type[T],
    *,
    logger: logging.Logger,
    key: object,
) -> T | None:
    """Decode + validate a cached Pydantic model, returning None on miss or schema mismatch.

    A missing entry (``raw is None``) and one the current schema can't parse both
    return None — the latter with a warning — so callers treat a schema-incompatible
    cache entry as a miss and recover from cold storage instead of crashing.
    """
    raw = to_str(raw)
    if raw is None:
        return None
    try:
        return model_cls.model_validate_json(raw)
    except ValidationError:
        logger.warning(
            "discarding incompatible cached %s %s — treating as cache miss",
            model_cls.__name__,
            key,
            exc_info=True,
        )
        return None
