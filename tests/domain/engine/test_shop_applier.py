import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.repositories import (
    LocalFileInventoryRepository,
    LocalFileWalletRepository,
)
from catchi.domain.engine import ShopApplier
from catchi.domain.events import BuyItemQueued, PurchasedItem
from catchi.domain.food import FoodType
from catchi.domain.inventory import Inventory
from catchi.domain.shop import ShopFactory, ShopTransactionService
from catchi.domain.wallet import Wallet


_NUM_SHARDS = 1


@pytest.fixture
def applier_factory(redis, tmp_path):
    def _build():
        wallets_repo = LocalFileWalletRepository(str(tmp_path / "wallets.json"))
        inventories_repo = LocalFileInventoryRepository(
            str(tmp_path / "inventories.json")
        )
        applier = ShopApplier(
            num_shards=_NUM_SHARDS,
            event_log=RedisStreamEventLog(redis),
            result_bus=RedisInteractionResultBus(redis),
            shop_transaction_service=ShopTransactionService(),
            shop_factory=ShopFactory(),
            wallets_repository=wallets_repo,
            inventories_repository=inventories_repo,
        )
        return applier, wallets_repo, inventories_repo

    return _build


async def _make_purchasable(wallets_repo, inventories_repo) -> tuple[Wallet, Inventory]:
    wallet = Wallet(balance=100)
    inventory = Inventory()
    await wallets_repo.save(wallet)
    await inventories_repo.save(inventory)
    return wallet, inventory


def _today_food(shop_factory: ShopFactory, now: datetime) -> FoodType:
    shop = shop_factory.create_shop(now)
    return shop.items_for_sale[0].food_type


async def test_handle_persists_new_wallet_and_inventory(applier_factory) -> None:
    applier, wallets_repo, inventories_repo = applier_factory()
    wallet, inventory = await _make_purchasable(wallets_repo, inventories_repo)
    cat_id = uuid.uuid4()
    now = datetime.now(tz=timezone.utc)
    food_type = _today_food(ShopFactory(), now)

    await applier.handle(
        BuyItemQueued(
            cat_id=cat_id,
            at=now,
            request_id=uuid.uuid4(),
            food_type=food_type,
            wallet_id=wallet.wallet_id,
            inventory_id=inventory.inventory_id,
        )
    )

    saved_wallet = await wallets_repo.get_by_id(wallet.wallet_id)
    saved_inventory = await inventories_repo.get_by_id(inventory.inventory_id)
    assert saved_wallet.balance < wallet.balance
    assert len(saved_inventory.items) == 1
    assert saved_inventory.items[0].food_type == food_type


async def test_handle_appends_purchased_item_fact(applier_factory, redis) -> None:
    applier, wallets_repo, inventories_repo = applier_factory()
    wallet, inventory = await _make_purchasable(wallets_repo, inventories_repo)
    cat_id = uuid.uuid4()
    now = datetime.now(tz=timezone.utc)
    food_type = _today_food(ShopFactory(), now)

    await applier.handle(
        BuyItemQueued(
            cat_id=cat_id,
            at=now,
            request_id=uuid.uuid4(),
            food_type=food_type,
            wallet_id=wallet.wallet_id,
            inventory_id=inventory.inventory_id,
        )
    )

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cat_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    facts = [e for _sid, e in events if isinstance(e, PurchasedItem)]
    assert len(facts) == 1
    assert facts[0].food_type == food_type


async def test_handle_publishes_result_to_bus(applier_factory, redis) -> None:
    applier, wallets_repo, inventories_repo = applier_factory()
    wallet, inventory = await _make_purchasable(wallets_repo, inventories_repo)
    cat_id = uuid.uuid4()
    now = datetime.now(tz=timezone.utc)
    food_type = _today_food(ShopFactory(), now)
    request_id = uuid.uuid4()

    await applier.handle(
        BuyItemQueued(
            cat_id=cat_id,
            at=now,
            request_id=request_id,
            food_type=food_type,
            wallet_id=wallet.wallet_id,
            inventory_id=inventory.inventory_id,
        )
    )

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "wallet" in result
    assert "inventory" in result


async def test_handle_publishes_error_when_item_unavailable(
    applier_factory, redis
) -> None:
    applier, wallets_repo, inventories_repo = applier_factory()
    wallet, inventory = await _make_purchasable(wallets_repo, inventories_repo)
    cat_id = uuid.uuid4()
    now = datetime.now(tz=timezone.utc)
    shop = ShopFactory().create_shop(now)
    sold_today = {item.food_type for item in shop.items_for_sale}
    other = next(f for f in FoodType if f not in sold_today)
    request_id = uuid.uuid4()

    await applier.handle(
        BuyItemQueued(
            cat_id=cat_id,
            at=now,
            request_id=request_id,
            food_type=other,
            wallet_id=wallet.wallet_id,
            inventory_id=inventory.inventory_id,
        )
    )

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert result.get("error") == "item_unavailable"
