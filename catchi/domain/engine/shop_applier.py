from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.adapters.repositories import (
    IInventoryRepository,
    IWalletRepository,
)
from catchi.domain.engine._base_applier import BaseApplier
from catchi.domain.engine._log_utils import short_cat_id
from catchi.domain.events import BuyItemQueued, PurchasedItem
from catchi.domain.shop import ShopFactory, ShopTransactionService

logger = logging.getLogger(__name__)


class ShopApplier(BaseApplier):
    """Authoritative handler for shop-purchase commands inside the engine.

    Loads wallet/inventory by id, runs the shop transaction service, persists
    the new wallet/inventory, appends a PurchasedItem fact, and publishes the
    result so the requesting entrypoint unblocks.
    """

    def __init__(
        self,
        *,
        num_shards: int,
        event_log: IEventLog,
        result_bus: IInteractionResultBus,
        shop_transaction_service: ShopTransactionService,
        shop_factory: ShopFactory,
        wallets_repository: IWalletRepository,
        inventories_repository: IInventoryRepository,
    ):
        self._num_shards = num_shards
        self._event_log = event_log
        self._result_bus = result_bus
        self._shop_transaction_service = shop_transaction_service
        self._shop_factory = shop_factory
        self._wallets_repository = wallets_repository
        self._inventories_repository = inventories_repository

    async def _handle(self, event: BuyItemQueued) -> None:
        try:
            wallet = await self._wallets_repository.get_by_id(event.wallet_id)
            inventory = await self._inventories_repository.get_by_id(event.inventory_id)
        except ValueError as err:
            await self._result_bus.publish(event.request_id, {"error": str(err)})
            return

        shop = self._shop_factory.create_shop(event.at)
        item_index = next(
            (
                i
                for i, item in enumerate(shop.items_for_sale)
                if item.food_type == event.food_type
            ),
            None,
        )
        if item_index is None:
            await self._result_bus.publish(
                event.request_id, {"error": "item_unavailable"}
            )
            return

        item = shop.items_for_sale[item_index]
        try:
            new_wallet, new_inventory = self._shop_transaction_service.buy_item(
                shop=shop, wallet=wallet, inventory=inventory, item_index=item_index
            )
        except ValueError as err:
            message = str(err)
            detail = (
                "insufficient_balance"
                if "Insufficient balance" in message
                else ("inventory_full" if "Inventory is full" in message else message)
            )
            await self._result_bus.publish(event.request_id, {"error": detail})
            return

        await self._wallets_repository.save(new_wallet)
        await self._inventories_repository.save(new_inventory)

        shard = compute_shard(event.cat_id, self._num_shards)
        await self._event_log.append(
            shard,
            PurchasedItem(
                cat_id=event.cat_id,
                at=event.at,
                food_type=item.food_type,
                price=item.price,
            ),
        )

        await self._result_bus.publish(
            event.request_id,
            {
                "wallet": new_wallet.model_dump(mode="json"),
                "inventory": new_inventory.model_dump(mode="json"),
                "food_type": item.food_type.value,
                "price": item.price,
            },
        )
        logger.info(
            "purchased cat=%s food=%s price=%s request=%s",
            short_cat_id(event.cat_id),
            item.food_type.value,
            item.price,
            event.request_id,
        )
