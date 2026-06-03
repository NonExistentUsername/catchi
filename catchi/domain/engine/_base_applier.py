from __future__ import annotations

import contextlib
import logging

from catchi.domain.engine._log_utils import short_cat_id


class BaseApplier:
    """Shared crash-handling wrapper for engine request appliers.

    Subclasses implement `_handle(event)`. `handle` runs it inside a guard that
    logs the crash, best-effort publishes an `internal` error to the requesting
    entrypoint (so the caller unblocks instead of timing out), and re-raises so
    the worker still sees the failure. Requires `self._result_bus`.

    The event is expected to carry `request_id`; `cat_id` is logged when present
    (house-scoped requests omit it).
    """

    async def handle(self, event):
        try:
            return await self._handle(event)
        except Exception:
            cat_id = getattr(event, "cat_id", None)
            logging.getLogger(type(self).__module__).exception(
                "%s crashed for request=%s cat=%s",
                type(self).__name__,
                event.request_id,
                short_cat_id(cat_id) if cat_id is not None else "-",
            )
            with contextlib.suppress(Exception):
                await self._result_bus.publish(
                    event.request_id, {"error": "internal"}
                )
            raise

    async def _handle(self, event):
        raise NotImplementedError
