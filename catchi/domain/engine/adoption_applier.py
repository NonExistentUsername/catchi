from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state import IHotStateCache
from catchi.adapters.hot_state.house_interface import IHouseHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.adapters.repositories.houses import IHouseRepository
from catchi.domain.cat import Cat, CatFactory
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.events import AdoptCatRequested, AdoptedCat, CatAddedToHouse
from catchi.domain.leveling import milestone_xp
from catchi.domain.services.profile_leveling_service import ProfileLevelingService

logger = logging.getLogger(__name__)


class CatAdoptionApplier(BaseApplier):
    """Authoritative handler for cat-adoption commands inside the engine.

    When the request carries a `house_id`, the applier reads the house from
    hot state, enforces `max_cat_capacity`, and updates both Cat and House
    aggregates atomically inside the same shard. When `house_id` is absent
    (legacy or test paths), the applier falls back to the original
    cat-id-keyed flow with no capacity check.
    """

    def __init__(
        self,
        *,
        num_shards: int,
        hot_state: IHotStateCache,
        event_log: IEventLog,
        result_bus: IInteractionResultBus,
        cat_factory: CatFactory | None = None,
        house_hot_state: IHouseHotStateCache | None = None,
        houses_repository: IHouseRepository | None = None,
        leveling_service: ProfileLevelingService | None = None,
    ):
        self._num_shards = num_shards
        self._hot_state = hot_state
        self._event_log = event_log
        self._result_bus = result_bus
        self._cat_factory = cat_factory or CatFactory()
        self._house_hot_state = house_hot_state
        self._houses_repository = houses_repository
        self._leveling_service = leveling_service

    async def _handle(self, event: AdoptCatRequested) -> Cat | None:
        if event.house_id is not None and self._house_hot_state is not None:
            return await self._handle_with_house(event)
        return await self._handle_without_house(event)

    async def _handle_without_house(self, event: AdoptCatRequested) -> Cat:
        cat = self._cat_factory.create_cat(
            name=event.name, new_cat_id=event.cat_id
        )
        await self._hot_state.set(cat.cat_id, cat)
        shard = compute_shard(cat.cat_id, self._num_shards)
        await self._event_log.append(
            shard,
            AdoptedCat(cat_id=cat.cat_id, at=event.at, cat=cat),
        )
        await self._result_bus.publish(
            event.request_id, {"cat": cat.model_dump(mode="json")}
        )
        logger.info(
            "adopted cat=%s name=%s breed=%s",
            short_cat_id(cat.cat_id),
            cat.name,
            cat.breed.value,
        )
        return cat

    async def _handle_with_house(self, event: AdoptCatRequested) -> Cat | None:
        assert event.house_id is not None
        assert self._house_hot_state is not None

        house = await self._house_hot_state.get(event.house_id)
        if house is None:
            await self._result_bus.publish(
                event.request_id,
                {"error": {"code": "house_missing", "house_id": str(event.house_id)}},
            )
            logger.warning(
                "rejecting adoption request=%s — house %s not in hot state",
                event.request_id,
                event.house_id,
            )
            return None

        if not house.can_add_cat():
            await self._result_bus.publish(
                event.request_id,
                {
                    "error": {
                        "code": "house_full",
                        "house_id": str(event.house_id),
                        "capacity": house.max_cat_capacity,
                    }
                },
            )
            logger.info(
                "rejecting adoption request=%s — house %s at capacity %d",
                event.request_id,
                event.house_id,
                house.max_cat_capacity,
            )
            return None

        cat = self._cat_factory.create_cat(
            name=event.name, new_cat_id=event.cat_id, house_id=event.house_id
        )
        new_house = house.add_cat(cat.cat_id)

        await self._hot_state.set(cat.cat_id, cat)
        await self._house_hot_state.set(new_house.house_id, new_house)
        if self._houses_repository is not None:
            await self._houses_repository.save(new_house)

        shard = compute_shard(event.house_id, self._num_shards)
        await self._event_log.append(
            shard,
            AdoptedCat(
                house_id=event.house_id,
                cat_id=cat.cat_id,
                at=event.at,
                cat=cat,
            ),
        )
        await self._event_log.append(
            shard,
            CatAddedToHouse(
                house_id=event.house_id,
                cat_id=cat.cat_id,
                at=event.at,
                source="adoption",
            ),
        )

        await self._result_bus.publish(
            event.request_id,
            {
                "cat": cat.model_dump(mode="json"),
                "house": new_house.model_dump(mode="json"),
            },
        )

        if self._leveling_service is not None:
            await self._leveling_service.award_experience(
                profile_id=house.profile_id,
                amount=milestone_xp("cat_adopted"),
                cat_id=cat.cat_id,
                house_id=event.house_id,
                at=event.at,
                cat_name=cat.name,
                breed=cat.breed.value,
            )

        logger.info(
            "adopted cat=%s name=%s breed=%s into house=%s",
            short_cat_id(cat.cat_id),
            cat.name,
            cat.breed.value,
            event.house_id,
        )
        return cat
