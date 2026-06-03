from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state import IHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.adapters.repositories import (
    IInventoryRepository,
    IWalletRepository,
)
from catchi.domain.behavior import Mood
from catchi.domain.cat import Cat
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.events import InteractionOccurred, InteractionQueued
from catchi.domain.leveling import interaction_xp
from catchi.domain.rewards import (
    get_success_interaction_reward,
    is_success_reaction,
)
from catchi.domain.services.interaction_service import InteractionService
from catchi.domain.services.profile_leveling_service import ProfileLevelingService

logger = logging.getLogger(__name__)


class InteractionApplier(BaseApplier):
    """Authoritative handler for queued interactions inside the engine.

    Resolves the reaction on hot-state cat, persists wallet/inventory side-effects,
    appends InteractionOccurred to the log, and publishes the result to the
    request's waiting entrypoint via the result bus.
    """

    def __init__(
        self,
        *,
        num_shards: int,
        hot_state: IHotStateCache,
        event_log: IEventLog,
        result_bus: IInteractionResultBus,
        interaction_service: InteractionService,
        wallets_repository: IWalletRepository,
        inventories_repository: IInventoryRepository,
        leveling_service: ProfileLevelingService | None = None,
    ):
        self._num_shards = num_shards
        self._hot_state = hot_state
        self._event_log = event_log
        self._result_bus = result_bus
        self._interaction_service = interaction_service
        self._wallets_repository = wallets_repository
        self._inventories_repository = inventories_repository
        self._leveling_service = leveling_service

    async def _handle(self, event: InteractionQueued) -> Cat | None:
        short_cat = short_cat_id(event.cat_id)
        interaction_name = type(event.interaction).__name__

        cat = await self._hot_state.get(event.cat_id)
        if cat is None:
            logger.warning(
                "applier: cat=%s not in hot state; dropping request=%s",
                short_cat,
                event.request_id,
            )
            await self._result_bus.publish(
                event.request_id, {"error": "cat_not_in_hot_state"}
            )
            return None

        try:
            wallet = await self._wallets_repository.get_by_id(event.wallet_id)
            inventory = await self._inventories_repository.get_by_id(
                event.inventory_id
            )
        except ValueError as err:
            logger.warning(
                "applier: missing wallet/inventory request=%s error=%s",
                event.request_id,
                err,
            )
            await self._result_bus.publish(event.request_id, {"error": str(err)})
            return None

        try:
            result = self._interaction_service.apply_interaction(
                cat, event.interaction, wallet, inventory, event.at
            )
        except ValueError as err:
            logger.info(
                "applier: domain refused request=%s error=%s",
                event.request_id,
                err,
            )
            await self._result_bus.publish(event.request_id, {"error": str(err)})
            return None

        reward_coins = (
            get_success_interaction_reward(event.interaction)
            if is_success_reaction(result.reaction)
            else 0
        )
        reaction_name = type(result.reaction).__name__
        shard = compute_shard(event.cat_id, self._num_shards)
        await self._event_log.append(
            shard,
            InteractionOccurred(
                cat_id=event.cat_id,
                at=event.at,
                request_id=event.request_id,
                interaction=event.interaction,
                reaction=result.reaction,
                reward_coins=reward_coins,
            ),
        )

        if result.wallet is not wallet:
            await self._wallets_repository.save(result.wallet)
        if result.inventory is not inventory:
            await self._inventories_repository.save(result.inventory)

        await self._hot_state.set(event.cat_id, result.cat)

        grant = None
        if (
            self._leveling_service is not None
            and event.profile_id is not None
            and is_success_reaction(result.reaction)
        ):
            grant = await self._leveling_service.award_experience(
                profile_id=event.profile_id,
                amount=interaction_xp(event.interaction),
                cat_id=event.cat_id,
                house_id=event.house_id,
                at=event.at,
                cat_name=result.cat.name,
                breed=result.cat.breed.value,
            )

        mood_value = (
            result.trace.mood.value
            if isinstance(result.trace.mood, Mood)
            else str(result.trace.mood)
        )
        logger.info(
            "applier: cat=%s %s -> %s mood=%s reward=%s request=%s",
            short_cat,
            interaction_name,
            reaction_name,
            mood_value,
            reward_coins,
            event.request_id,
        )
        await self._result_bus.publish(
            event.request_id,
            {
                "reaction": result.reaction.model_dump(mode="json"),
                "mood": mood_value,
                "cat": result.cat.model_dump(mode="json"),
                "wallet": result.wallet.model_dump(mode="json"),
                "inventory": result.inventory.model_dump(mode="json"),
                "reward_coins": reward_coins,
                "level": grant.level if grant is not None else None,
                "total_xp": grant.total_xp if grant is not None else None,
                "leveled_up": grant.levels_gained > 0 if grant is not None else False,
            },
        )
        return result.cat
