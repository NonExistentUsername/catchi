from __future__ import annotations

from fastapi import HTTPException


def require_engine_result(result: dict | None) -> dict:
    """Validate an engine result for an HTTP handler and return it.

    Raises ``503 engine_busy`` when the engine didn't answer in time
    (``result is None``) and ``400`` with the engine's error payload when it
    reports one. Otherwise returns the dict for the caller to read.
    """
    if result is None:
        raise HTTPException(status_code=503, detail="engine_busy")
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result
