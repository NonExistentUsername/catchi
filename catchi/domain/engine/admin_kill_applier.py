from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state import IHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.cat import Cat
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.engine.death_side_effects import DeathSideEffects
from catchi.domain.events import AdminKillCatRequested, CatDied

logger = logging.getLogger(__name__)


class AdminKillCatApplier(BaseApplier):
    """Force-kills a cat at admin request.

    Always emits CatDied(cause="admin") to the event log for replay/audit.
    Side effects (memorial, profile clear, user notification) are gated by
    `event.silent`:
      - silent=False → full natural-death side effects (notification + memorial)
      - silent=True  → profile is still cleared so re-adoption is unlocked,
        but no memorial entry and no Telegram notification.
    """

    def __init__(
        self,
        *,
        num_shards: int,
        hot_state: IHotStateCache,
        event_log: IEventLog,
        result_bus: IInteractionResultBus,
        death_side_effects: DeathSideEffects,
    ):
        self._num_shards = num_shards
        self._hot_state = hot_state
        self._event_log = event_log
        self._result_bus = result_bus
        self._side_effects = death_side_effects

    async def _handle(self, event: AdminKillCatRequested) -> Cat | None:
        cat = await self._hot_state.get(event.cat_id)
        if cat is None:
            await self._result_bus.publish(
                event.request_id, {"error": "cat_missing"}
            )
            return None
        if cat.is_dead:
            await self._result_bus.publish(
                event.request_id, {"error": "already_dead"}
            )
            return cat

        dead = cat.die()
        await self._hot_state.set(dead.cat_id, dead)

        age_seconds = max(0.0, (event.at - dead.born_at).total_seconds())
        died = CatDied(
            cat_id=dead.cat_id,
            at=event.at,
            cause="admin",
            final_stage=dead.life_stage,
            age_seconds=age_seconds,
        )
        shard = compute_shard(dead.cat_id, self._num_shards)
        await self._event_log.append(shard, died)

        await self._side_effects.apply(
            dead,
            died,
            with_memorial=not event.silent,
            with_notification=not event.silent,
        )

        await self._result_bus.publish(
            event.request_id, {"cat": dead.model_dump(mode="json")}
        )
        logger.info(
            "admin killed cat=%s actor=%s silent=%s",
            short_cat_id(dead.cat_id),
            event.actor_telegram_id,
            event.silent,
        )
        return dead
