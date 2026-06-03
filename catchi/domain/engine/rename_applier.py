from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state import IHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.cat import Cat
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.events import CatRenamed, CatRenameRequested

logger = logging.getLogger(__name__)


class CatRenameApplier(BaseApplier):
    """Authoritative handler for cat-rename commands inside the engine.

    Loads the cat from hot state, applies the new name, updates hot state,
    appends the CatRenamed fact for replay, and publishes the result so the
    requesting entrypoint unblocks.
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

    async def _handle(self, event: CatRenameRequested) -> Cat | None:
        cat = await self._hot_state.get(event.cat_id)
        if cat is None:
            logger.warning(
                "rename target missing cat=%s request=%s",
                short_cat_id(event.cat_id),
                event.request_id,
            )
            await self._result_bus.publish(
                event.request_id, {"error": "cat_missing"}
            )
            return None
        if cat.is_dead:
            await self._result_bus.publish(
                event.request_id, {"error": "cat_dead"}
            )
            return None

        renamed = cat.with_new_name(event.new_name)
        await self._hot_state.set(renamed.cat_id, renamed)
        shard = compute_shard(renamed.cat_id, self._num_shards)
        await self._event_log.append(
            shard,
            CatRenamed(
                cat_id=renamed.cat_id, at=event.at, new_name=event.new_name
            ),
        )
        await self._result_bus.publish(
            event.request_id, {"cat": renamed.model_dump(mode="json")}
        )
        logger.info(
            "renamed cat=%s new_name=%s",
            short_cat_id(renamed.cat_id),
            renamed.name,
        )
        return renamed
