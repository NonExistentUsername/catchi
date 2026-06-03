from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state import IHotStateCache
from catchi.adapters.hot_state.house_interface import IHouseHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.adapters.repositories import IProfileRepository
from catchi.adapters.repositories.houses import IHouseRepository
from catchi.adapters.snapshot_store import ISnapshotStore
from catchi.domain.cat import Cat, CatFactory
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.events import (
    AdminSilentReadoptRequested,
    AdminSilentReadopted,
    AdoptedCat,
    CatAddedToHouse,
    CatRemovedFromHouse,
)

logger = logging.getLogger(__name__)


class AdminSilentReadoptApplier(BaseApplier):
    """Replaces a user's current cat with a fresh one — silently.

    Semantics:
      - Old cat: when ``purge_old=True``, removed from hot state and snapshot
        store (no CatDied, no memorial, no death notification) and emits
        ``CatRemovedFromHouse(reason="admin_readopt_purge")`` per cat.
      - New cat: created via CatFactory and persisted to hot state, then added
        to the house. Capacity is bypassed for the admin path.
      - Rejection: when ``purge_old=False`` and the house is non-empty, the
        applier publishes ``{"error": {"code": "house_not_empty", ...}}`` and
        does nothing else — the operator must explicitly request purging.
      - Event log: ``AdoptedCat(new_cat)``, ``CatAddedToHouse(source="admin_readopt")``,
        and ``AdminSilentReadopted`` are appended for durability/replay/audit.

    The old cat's pre-existing events stay in the Redis Stream (it's append-only),
    but every user-facing surface (memorial JSON, hot state, snapshot) is
    cleaned so the user sees a fresh kitten with no history.
    """

    def __init__(
        self,
        *,
        num_shards: int,
        hot_state: IHotStateCache,
        event_log: IEventLog,
        result_bus: IInteractionResultBus,
        profile_repository: IProfileRepository,
        snapshot_store: ISnapshotStore,
        cat_factory: CatFactory | None = None,
        house_hot_state: IHouseHotStateCache | None = None,
        houses_repository: IHouseRepository | None = None,
    ):
        self._num_shards = num_shards
        self._hot_state = hot_state
        self._event_log = event_log
        self._result_bus = result_bus
        self._profile_repository = profile_repository
        self._snapshot_store = snapshot_store
        self._cat_factory = cat_factory or CatFactory()
        self._house_hot_state = house_hot_state
        self._houses_repository = houses_repository

    async def _handle(self, event: AdminSilentReadoptRequested) -> Cat | None:
        try:
            profile = await self._profile_repository.get_by_identity(
                "telegram", str(event.target_telegram_id)
            )
        except Exception:
            logger.warning(
                "silent readopt: failed to load profile for telegram_id=%s",
                event.target_telegram_id,
                exc_info=True,
            )
            await self._result_bus.publish(
                event.request_id, {"error": "profile_missing"}
            )
            return None

        house = None
        if profile.house_id is not None and self._house_hot_state is not None:
            house = await self._house_hot_state.get(profile.house_id)
        # The "old" cat to purge is the first cat in the house (capacity 1 today).
        old_cat_id = house.cats[0] if house is not None and house.cats else None

        if house is not None and house.cats and not event.purge_old:
            await self._result_bus.publish(
                event.request_id,
                {
                    "error": {
                        "code": "house_not_empty",
                        "house_id": str(house.house_id),
                        "cats": [str(c) for c in house.cats],
                    }
                },
            )
            logger.info(
                "rejecting silent readopt request=%s — house %s holds %d cats and purge_old=False",
                event.request_id,
                house.house_id,
                len(house.cats),
            )
            return None

        if event.purge_old and house is not None and house.cats:
            for old in list(house.cats):
                house = house.remove_cat(old)
                shard = compute_shard(house.house_id, self._num_shards)
                await self._event_log.append(
                    shard,
                    CatRemovedFromHouse(
                        house_id=house.house_id,
                        cat_id=old,
                        at=event.at,
                        reason="admin_readopt_purge",
                    ),
                )

        new_cat = self._cat_factory.create_cat(
            name=event.name,
            new_cat_id=event.cat_id,
            house_id=profile.house_id,
        )
        new_house = house.add_cat(new_cat.cat_id) if house is not None else None

        # Purge the old cat BEFORE publishing the new house state. If we
        # wrote the new house first, a partial failure here could leave the
        # old cat lingering in hot state — it would be re-loaded into the
        # worker's _owned map on bootstrap and tick spuriously, possibly
        # emitting CatDied for a cat the user can no longer see.
        if event.purge_old and old_cat_id is not None:
            try:
                await self._hot_state.delete(old_cat_id)
            except Exception:
                logger.warning(
                    "silent readopt: failed to purge hot state for old cat=%s",
                    short_cat_id(old_cat_id),
                    exc_info=True,
                )
            try:
                await self._snapshot_store.delete(old_cat_id)
            except Exception:
                logger.warning(
                    "silent readopt: failed to purge snapshot for old cat=%s",
                    short_cat_id(old_cat_id),
                    exc_info=True,
                )

        await self._hot_state.set(new_cat.cat_id, new_cat)

        if new_house is not None:
            await self._house_hot_state.set(new_house.house_id, new_house)
            if self._houses_repository is not None:
                await self._houses_repository.save(new_house)

        # When a house is involved, prefer its shard so the readopt's
        # facts land alongside the cat purge events from earlier.
        shard_anchor = (
            new_house.house_id if new_house is not None else new_cat.cat_id
        )
        shard = compute_shard(shard_anchor, self._num_shards)

        # AdoptedCat keeps the new cat replay-able after a snapshot wipe.
        await self._event_log.append(
            shard,
            AdoptedCat(
                house_id=new_house.house_id if new_house is not None else None,
                cat_id=new_cat.cat_id,
                at=event.at,
                cat=new_cat,
            ),
        )
        if new_house is not None:
            await self._event_log.append(
                shard,
                CatAddedToHouse(
                    house_id=new_house.house_id,
                    cat_id=new_cat.cat_id,
                    at=event.at,
                    source="admin_readopt",
                ),
            )
        await self._event_log.append(
            shard,
            AdminSilentReadopted(
                house_id=new_house.house_id if new_house is not None else None,
                cat_id=new_cat.cat_id,
                at=event.at,
                actor_telegram_id=event.actor_telegram_id,
                target_telegram_id=event.target_telegram_id,
                previous_cat_id=old_cat_id,
            ),
        )

        await self._result_bus.publish(
            event.request_id, {"cat": new_cat.model_dump(mode="json")}
        )
        logger.info(
            "admin silent readopt actor=%s target=%s old=%s new=%s",
            event.actor_telegram_id,
            event.target_telegram_id,
            short_cat_id(old_cat_id) if old_cat_id else None,
            short_cat_id(new_cat.cat_id),
        )
        return new_cat
