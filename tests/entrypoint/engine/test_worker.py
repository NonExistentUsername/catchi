import uuid
from datetime import datetime, timedelta, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.repositories import (
    LocalFileInventoryRepository,
    LocalFileWalletRepository,
)
from catchi.adapters.snapshot_store import LocalFileSnapshotStore
from catchi.domain.behavior import InteractionResolver
from catchi.domain.cat import CatFactory, PassiveCatUpdater
from catchi.domain.cat.sleep_strategy import SleepStrategy
from catchi.domain.engine import (
    CatAdoptionApplier,
    InteractionApplier,
    MoodWatcher,
    ShopApplier,
    SleepWatcher,
    TickProcessor,
)
from catchi.domain.events import (
    AdoptCatRequested,
    AdoptedCat,
    BuyItemQueued,
    InteractionQueued,
    PurchasedItem,
    WentToSleep,
)
from catchi.domain.interactions import Pet
from catchi.domain.inventory import Inventory
from catchi.domain.needs import Needs, PassiveNeedsUpdater
from catchi.domain.services.interaction_service import InteractionService
from catchi.domain.shop import ShopFactory, ShopTransactionService
from catchi.domain.wallet import Wallet
from catchi.entrypoint.engine.worker import ShardWorker

_NUM_SHARDS = 1


@pytest.fixture
def worker_factory(redis, tmp_path):
    def _build(*, with_applier: bool = True) -> ShardWorker:
        processor = TickProcessor(
            passive_updater=PassiveCatUpdater(PassiveNeedsUpdater()),
            sleep_watcher=SleepWatcher(SleepStrategy()),
            mood_watcher=MoodWatcher(),
        )
        hot_state = RedisHotStateCache(redis)
        event_log = RedisStreamEventLog(redis)
        result_bus = RedisInteractionResultBus(redis)

        applier = None
        if with_applier:
            wallets_repo = LocalFileWalletRepository(str(tmp_path / "wallets.json"))
            inventories_repo = LocalFileInventoryRepository(
                str(tmp_path / "inventories.json")
            )
            applier = InteractionApplier(
                num_shards=_NUM_SHARDS,
                hot_state=hot_state,
                event_log=event_log,
                result_bus=result_bus,
                interaction_service=InteractionService(
                    InteractionResolver(),
                    PassiveCatUpdater(PassiveNeedsUpdater()),
                ),
                wallets_repository=wallets_repo,
                inventories_repository=inventories_repo,
            )

        adoption_applier = CatAdoptionApplier(
            num_shards=_NUM_SHARDS,
            hot_state=hot_state,
            event_log=event_log,
            result_bus=result_bus,
        )

        shop_wallets_repo = LocalFileWalletRepository(str(tmp_path / "wallets.json"))
        shop_inventories_repo = LocalFileInventoryRepository(
            str(tmp_path / "inventories.json")
        )
        shop_applier = ShopApplier(
            num_shards=_NUM_SHARDS,
            event_log=event_log,
            result_bus=result_bus,
            shop_transaction_service=ShopTransactionService(),
            shop_factory=ShopFactory(),
            wallets_repository=shop_wallets_repo,
            inventories_repository=shop_inventories_repo,
        )

        return ShardWorker(
            shard_index=0,
            num_shards=_NUM_SHARDS,
            tick_hz=20,
            snapshot_every_n_ticks=1,
            hot_state=hot_state,
            event_log=event_log,
            snapshot_store=LocalFileSnapshotStore(tmp_path),
            tick_processor=processor,
            interaction_applier=applier,
            adoption_applier=adoption_applier,
            shop_applier=shop_applier,
        )

    return _build


async def test_adopt_cat_requested_routes_through_engine(worker_factory, redis) -> None:
    worker = worker_factory()
    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat_id, _NUM_SHARDS)
    await event_log.append(
        shard,
        AdoptCatRequested(
            cat_id=cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            name="Mochi",
        ),
    )

    await worker.run_once()

    cache = RedisHotStateCache(redis)
    stored = await cache.get(cat_id)
    assert stored is not None
    assert stored.name == "Mochi"

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "cat" in result


async def test_adopted_cat_event_populates_hot_state(worker_factory, redis) -> None:
    worker = worker_factory()
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    await event_log.append(
        shard, AdoptedCat(cat_id=cat.cat_id, at=datetime.now(tz=timezone.utc), cat=cat)
    )

    await worker.run_once()

    cache = RedisHotStateCache(redis)
    stored = await cache.get(cat.cat_id)
    assert stored is not None
    assert stored.cat_id == cat.cat_id


async def test_interaction_queued_resolves_and_updates_hot_state(
    worker_factory, redis, tmp_path
) -> None:
    worker = worker_factory()
    cat = CatFactory().create_cat(name="Mochi", seed=1)

    wallet = Wallet()
    inventory = Inventory()
    wallets_repo = LocalFileWalletRepository(str(tmp_path / "wallets.json"))
    inventories_repo = LocalFileInventoryRepository(str(tmp_path / "inventories.json"))
    await wallets_repo.save(wallet)
    await inventories_repo.save(inventory)

    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    await event_log.append(
        shard, AdoptedCat(cat_id=cat.cat_id, at=datetime.now(tz=timezone.utc), cat=cat)
    )
    request_id = uuid.uuid4()
    await event_log.append(
        shard,
        InteractionQueued(
            cat_id=cat.cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            interaction=Pet(duration_seconds=5.0),
            wallet_id=wallet.wallet_id,
            inventory_id=inventory.inventory_id,
        ),
    )

    await worker.run_once()

    cache = RedisHotStateCache(redis)
    stored = await cache.get(cat.cat_id)
    assert stored is not None
    assert len(stored.interaction_history) == 1

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "reaction" in result


async def test_tick_emits_sleep_event_to_stream(worker_factory, redis) -> None:
    worker = worker_factory()
    sleepy = CatFactory().create_cat(name="Mochi", seed=1)
    sleepy = sleepy.model_copy(
        update={
            "needs": Needs(**{**sleepy.needs.model_dump(), "sleepiness": 0.8}),
            "last_tick_update": datetime.now(tz=timezone.utc) - timedelta(seconds=5),
        }
    )
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(sleepy.cat_id, _NUM_SHARDS)
    await event_log.append(
        shard,
        AdoptedCat(cat_id=sleepy.cat_id, at=datetime.now(tz=timezone.utc), cat=sleepy),
    )

    await worker.run_once()

    all_events = await event_log.read_after(shard, "0", count=100)
    assert any(isinstance(e, WentToSleep) for _sid, e in all_events)


async def test_snapshot_written_after_tick(worker_factory, redis, tmp_path) -> None:
    worker = worker_factory()
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    await event_log.append(
        shard, AdoptedCat(cat_id=cat.cat_id, at=datetime.now(tz=timezone.utc), cat=cat)
    )

    await worker.run_once()

    snapshot_store = LocalFileSnapshotStore(tmp_path)
    # run_once does not invoke snapshot cadence; call the loop helpers directly.
    await worker.snapshot_all()
    assert await snapshot_store.load_latest(cat.cat_id) is not None


async def test_snapshot_skips_unchanged_cats(worker_factory, redis, tmp_path) -> None:
    worker = worker_factory()
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    await event_log.append(
        shard, AdoptedCat(cat_id=cat.cat_id, at=datetime.now(tz=timezone.utc), cat=cat)
    )

    await worker.run_once()
    await worker.snapshot_all()

    snapshot_path = tmp_path / f"{cat.cat_id}.json"
    assert snapshot_path.exists()
    snapshot_path.unlink()

    await worker.snapshot_all()
    assert not snapshot_path.exists()


async def test_buy_item_queued_routes_through_engine(
    worker_factory, redis, tmp_path
) -> None:
    worker = worker_factory()
    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()

    wallet = Wallet(balance=100)
    inventory = Inventory()
    wallets_repo = LocalFileWalletRepository(str(tmp_path / "wallets.json"))
    inventories_repo = LocalFileInventoryRepository(str(tmp_path / "inventories.json"))
    await wallets_repo.save(wallet)
    await inventories_repo.save(inventory)

    now = datetime.now(tz=timezone.utc)
    today_food = ShopFactory().create_shop(now).items_for_sale[0].food_type
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat_id, _NUM_SHARDS)
    await event_log.append(
        shard,
        BuyItemQueued(
            cat_id=cat_id,
            at=now,
            request_id=request_id,
            food_type=today_food,
            wallet_id=wallet.wallet_id,
            inventory_id=inventory.inventory_id,
        ),
    )

    await worker.run_once()

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "wallet" in result
    saved_wallet = await wallets_repo.get_by_id(wallet.wallet_id)
    assert saved_wallet.balance < 100

    facts = [
        e
        for _sid, e in await event_log.read_after(shard, "0", count=20)
        if isinstance(e, PurchasedItem)
    ]
    assert len(facts) == 1


async def test_events_for_other_shards_are_ignored(redis, tmp_path) -> None:
    processor = TickProcessor(
        passive_updater=PassiveCatUpdater(PassiveNeedsUpdater()),
        sleep_watcher=SleepWatcher(SleepStrategy()),
        mood_watcher=MoodWatcher(),
    )
    worker = ShardWorker(
        shard_index=0,
        num_shards=4,
        tick_hz=20,
        snapshot_every_n_ticks=10,
        hot_state=RedisHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        snapshot_store=LocalFileSnapshotStore(tmp_path),
        tick_processor=processor,
    )
    event_log = RedisStreamEventLog(redis)
    cache = RedisHotStateCache(redis)

    # Find a cat_id whose shard under num_shards=4 is NOT 0.
    for _ in range(100):
        candidate = CatFactory().create_cat(name="Other", seed=None)
        if compute_shard(candidate.cat_id, 4) != 0:
            break
    # Append to *this* worker's shard stream (0) — worker must still skip by cat shard.
    await event_log.append(
        0,
        AdoptedCat(
            cat_id=candidate.cat_id,
            at=datetime.now(tz=timezone.utc),
            cat=candidate,
        ),
    )

    await worker.run_once()

    assert await cache.get(candidate.cat_id) is None
