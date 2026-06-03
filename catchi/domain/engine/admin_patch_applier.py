from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state import IHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.admin import build_patch_update
from catchi.domain.cat import Cat
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.events import AdminCatPatched, AdminCatPatchRequested

logger = logging.getLogger(__name__)


class AdminCatPatchApplier(BaseApplier):
    """Applies an arbitrary AdminCatPatch to a cat.

    Bypasses the usual liveness/awake checks: admin patches are intentionally
    powerful (they can fix corrupted state, including on dead cats).
    """

    def __init__(
        self,
        *,
        num_shards: int,
        hot_state: IHotStateCache,
        event_log: IEventLog,
        result_bus: IInteractionResultBus,
    ):
        self._num_shards = num_shards
        self._hot_state = hot_state
        self._event_log = event_log
        self._result_bus = result_bus

    async def _handle(self, event: AdminCatPatchRequested) -> Cat | None:
        cat = await self._hot_state.get(event.cat_id)
        if cat is None:
            await self._result_bus.publish(
                event.request_id, {"error": "cat_missing"}
            )
            return None

        update = build_patch_update(cat, event.patch)
        if not update:
            # Empty patch — return current state without touching the log.
            await self._result_bus.publish(
                event.request_id, {"cat": cat.model_dump(mode="json")}
            )
            return cat

        patched = cat.model_copy(update=update)
        await self._hot_state.set(patched.cat_id, patched)
        shard = compute_shard(patched.cat_id, self._num_shards)
        await self._event_log.append(
            shard,
            AdminCatPatched(
                cat_id=patched.cat_id,
                at=event.at,
                actor_telegram_id=event.actor_telegram_id,
                patch=event.patch,
            ),
        )
        await self._result_bus.publish(
            event.request_id, {"cat": patched.model_dump(mode="json")}
        )
        logger.info(
            "admin patched cat=%s actor=%s fields=%s",
            short_cat_id(patched.cat_id),
            event.actor_telegram_id,
            sorted(update.keys()),
        )
        return patched
