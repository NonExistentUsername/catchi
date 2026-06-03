from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state.house_interface import IHouseHotStateCache
from catchi.adapters.notification_bus import (
    INotificationBus,
    LifecycleNotification,
)
from catchi.adapters.repositories import IMemorialRepository
from catchi.adapters.repositories.houses import IHouseRepository
from catchi.domain.cat import Cat
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.events import CatDied, CatRemovedFromHouse
from catchi.domain.house import House
from catchi.domain.memorial import CatMemorial

logger = logging.getLogger(__name__)


class DeathSideEffects:
    """Persist a memorial, free the user's house slot, and notify them.

    Used both by ShardWorker (natural deaths emitted by the tick processor)
    and by the admin force-kill applier. Each side effect is independently
    skippable so admin can run a kill without a memorial or notification.

    The owning user's `profile_id` is read off the cat's House (the house
    holds it denormalized so we don't have to query Profile here). The slot
    is freed via a `CatRemovedFromHouse` fact event so the state mutation is
    visible in the event log alongside the `CatDied` fact. If the cat has no
    `house_id` (truly legacy data with no migration ever run) all
    house-related side effects are skipped — memorial and notification are
    skipped too because the owner is unknown.
    """

    def __init__(
        self,
        *,
        memorial_repository: IMemorialRepository | None,
        notification_bus: INotificationBus | None,
        house_hot_state: IHouseHotStateCache | None = None,
        houses_repository: IHouseRepository | None = None,
        event_log: IEventLog | None = None,
        num_shards: int | None = None,
    ):
        self._memorial_repository = memorial_repository
        self._notification_bus = notification_bus
        self._house_hot_state = house_hot_state
        self._houses_repository = houses_repository
        self._event_log = event_log
        self._num_shards = num_shards

    async def apply(
        self,
        cat: Cat,
        event: CatDied,
        *,
        with_memorial: bool = True,
        with_notification: bool = True,
    ) -> None:
        house = await self._read_house(cat)
        if house is None:
            logger.warning(
                "cat %s died but no owning house found — side effects skipped",
                short_cat_id(cat.cat_id),
            )
            return

        if with_memorial and self._memorial_repository is not None:
            memorial = CatMemorial(
                cat_id=cat.cat_id,
                profile_id=house.profile_id,
                name=cat.name,
                breed=cat.breed,
                born_at=cat.born_at,
                died_at=event.at,
                lifespan_seconds=event.age_seconds,
                final_stage=event.final_stage,
                cause_of_death=event.cause,
                interaction_count=len(cat.interaction_history),
            )
            try:
                await self._memorial_repository.add(memorial)
            except Exception:
                logger.warning(
                    "failed to write memorial for cat %s",
                    short_cat_id(cat.cat_id),
                    exc_info=True,
                )

        await self._free_house_slot(house=house, cat=cat, event=event)

        if with_notification and self._notification_bus is not None:
            notification = LifecycleNotification(
                kind="cat_died",
                profile_id=house.profile_id,
                cat_name=cat.name,
                breed=cat.breed.value,
                lifespan_seconds=event.age_seconds,
                cause=event.cause,
            )
            try:
                await self._notification_bus.publish(notification)
            except Exception:
                logger.warning(
                    "failed to publish death notification for cat=%s",
                    short_cat_id(cat.cat_id),
                    exc_info=True,
                )

    async def _read_house(self, cat: Cat) -> House | None:
        if cat.house_id is None or self._house_hot_state is None:
            return None
        try:
            house = await self._house_hot_state.get(cat.house_id)
        except Exception:
            logger.warning(
                "failed to read house hot state for cat=%s house=%s",
                short_cat_id(cat.cat_id),
                cat.house_id,
                exc_info=True,
            )
            return None
        if house is not None:
            return house
        if self._houses_repository is None:
            return None
        try:
            return await self._houses_repository.get_by_id(cat.house_id)
        except ValueError:
            return None

    async def _free_house_slot(
        self,
        *,
        house: House,
        cat: Cat,
        event: CatDied,
    ) -> None:
        """Remove a dead cat from its house and persist the freed slot.

        Hot state is updated first; cold storage second. If the cold-storage
        write fails after hot state succeeded, the slot reads as free in Redis
        but full on disk. After a Redis flush + cold-recovery the slot will
        appear full again, blocking re-adoption — operators should treat the
        cold-write failure log as a signal to reconcile manually (typically
        by re-running the death event through the worker after Redis is
        restored).
        """
        if cat.cat_id not in house.cats or self._house_hot_state is None:
            return

        new_house = house.remove_cat(cat.cat_id)
        try:
            await self._house_hot_state.set(new_house.house_id, new_house)
        except Exception:
            logger.warning(
                "failed to update house hot state cat=%s house=%s",
                short_cat_id(cat.cat_id),
                house.house_id,
                exc_info=True,
            )
            return
        if self._houses_repository is not None:
            try:
                await self._houses_repository.save(new_house)
            except Exception:
                logger.warning(
                    "failed to persist house cat=%s house=%s",
                    short_cat_id(cat.cat_id),
                    house.house_id,
                    exc_info=True,
                )

        if self._event_log is not None and self._num_shards is not None:
            reason = "admin_kill" if event.cause == "admin" else "death"
            shard = compute_shard(new_house.house_id, self._num_shards)
            try:
                await self._event_log.append(
                    shard,
                    CatRemovedFromHouse(
                        house_id=new_house.house_id,
                        cat_id=cat.cat_id,
                        at=event.at,
                        reason=reason,
                    ),
                )
            except Exception:
                logger.warning(
                    "failed to append CatRemovedFromHouse cat=%s house=%s",
                    short_cat_id(cat.cat_id),
                    house.house_id,
                    exc_info=True,
                )
