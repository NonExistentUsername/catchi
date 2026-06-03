from __future__ import annotations

import contextlib
import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state.house_interface import IHouseHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.adapters.repositories.houses import IHouseRepository
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.events import HouseCreated, HouseCreationRequested
from catchi.domain.house import House

logger = logging.getLogger(__name__)


class HouseCreationApplier(BaseApplier):
    """Authoritative handler for HouseCreationRequested commands.

    Idempotent: re-applying a request whose house already exists
    re-publishes the cached state to the result bus rather than
    overwriting it.
    """

    def __init__(
        self,
        *,
        num_shards: int,
        house_hot_state: IHouseHotStateCache,
        event_log: IEventLog,
        result_bus: IInteractionResultBus,
        houses_repository: IHouseRepository | None = None,
    ):
        self._num_shards = num_shards
        self._house_hot_state = house_hot_state
        self._event_log = event_log
        self._result_bus = result_bus
        self._houses_repository = houses_repository

    async def _handle(self, event: HouseCreationRequested) -> House | None:
        assert event.house_id is not None, "HouseCreationRequested needs house_id"

        # `profile_id` is only optional for backward-compat decoding of legacy
        # events; a live command must carry one. Guard so we never try to build a
        # House without an owner.
        if event.profile_id is None:
            logger.warning(
                "dropping HouseCreationRequested request=%s house=%s — no profile_id",
                event.request_id,
                event.house_id,
            )
            with contextlib.suppress(Exception):
                await self._result_bus.publish(
                    event.request_id, {"error": "missing_profile_id"}
                )
            return None

        cached = await self._house_hot_state.get(event.house_id)
        if cached is not None:
            await self._result_bus.publish(
                event.request_id, {"house": cached.model_dump(mode="json")}
            )
            return cached

        # Cache miss but cold-storage may already hold the house from a prior
        # successful run (e.g., Redis was flushed). Treat that as idempotent
        # too: rehydrate hot state and return without re-emitting HouseCreated.
        if self._houses_repository is not None:
            try:
                stored = await self._houses_repository.get_by_id(event.house_id)
            except ValueError:
                stored = None
            except Exception:
                logger.exception(
                    "houses repository read failed for house_id=%s — propagating",
                    event.house_id,
                )
                raise
            if stored is not None:
                await self._house_hot_state.set(stored.house_id, stored)
                await self._result_bus.publish(
                    event.request_id, {"house": stored.model_dump(mode="json")}
                )
                return stored

        house = House(
            house_id=event.house_id,
            profile_id=event.profile_id,
            cats=[],
            max_cat_capacity=event.initial_capacity,
            created_at=event.at,
        )
        await self._house_hot_state.set(house.house_id, house)
        if self._houses_repository is not None:
            await self._houses_repository.save(house)

        shard = compute_shard(event.house_id, self._num_shards)
        await self._event_log.append(
            shard,
            HouseCreated(
                house_id=house.house_id,
                at=event.at,
                request_id=event.request_id,
                profile_id=house.profile_id,
                max_cat_capacity=house.max_cat_capacity,
            ),
        )
        await self._result_bus.publish(
            event.request_id, {"house": house.model_dump(mode="json")}
        )
        logger.info(
            "created house=%s profile_id=%s capacity=%d",
            house.house_id,
            house.profile_id,
            house.max_cat_capacity,
        )
        return house
