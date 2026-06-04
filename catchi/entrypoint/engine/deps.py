from __future__ import annotations

from pathlib import Path

from redis.asyncio import Redis

from catchi.adapters.event_log import RedisStreamEventLog
from catchi.adapters.hot_state import RedisHotStateCache, RedisHouseHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.leaderboard import RedisLeaderboard
from catchi.adapters.notification_bus import RedisPubSubNotificationBus
from catchi.adapters.repositories import (
    LocalFileHouseRepository,
    LocalFileInventoryRepository,
    LocalFileMemorialRepository,
    LocalFileProfileRepository,
    LocalFileWalletRepository,
)
from catchi.adapters.snapshot_store import LocalFileSnapshotStore
from catchi.config import settings
from catchi.domain.behavior import InteractionResolver
from catchi.domain.cat import PassiveCatUpdater
from catchi.domain.cat.sleep_strategy import SleepStrategy
from catchi.domain.engine import (
    AdminCatPatchApplier,
    AdminKillCatApplier,
    AdminSilentReadoptApplier,
    CatAdoptionApplier,
    CatRenameApplier,
    DeathSideEffects,
    DeathWatcher,
    HouseCreationApplier,
    InteractionApplier,
    LifeStageWatcher,
    MoodWatcher,
    ShopApplier,
    SleepWatcher,
    TickProcessor,
)
from catchi.domain.lifecycle import LifecycleConfig
from catchi.domain.needs import PassiveNeedsUpdater
from catchi.domain.services.interaction_service import InteractionService
from catchi.domain.services.profile_leveling_service import ProfileLevelingService
from catchi.domain.shop import ShopFactory, ShopTransactionService
from catchi.entrypoint.engine.worker import ShardWorker


def build_worker() -> ShardWorker:
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    redis_client: Redis = Redis.from_url(settings.redis_url, decode_responses=False)
    event_log = RedisStreamEventLog(redis_client, maxlen=settings.engine_stream_maxlen)
    hot_state = RedisHotStateCache(redis_client)
    house_hot_state = RedisHouseHotStateCache(redis_client)
    result_bus = RedisInteractionResultBus(redis_client)

    wallets_repository = LocalFileWalletRepository(str(data_dir / "wallets.json"))
    inventories_repository = LocalFileInventoryRepository(
        str(data_dir / "inventories.json")
    )
    profiles_repository = LocalFileProfileRepository(str(data_dir / "profiles.json"))
    memorials_repository = LocalFileMemorialRepository(str(data_dir / "memorials.json"))
    houses_repository = LocalFileHouseRepository(str(data_dir / "houses.json"))
    notification_bus = RedisPubSubNotificationBus(redis_client)
    leaderboard = RedisLeaderboard(redis_client)

    leveling_service = ProfileLevelingService(
        num_shards=settings.engine_num_shards,
        profiles_repository=profiles_repository,
        event_log=event_log,
        notification_bus=notification_bus,
        houses_repository=houses_repository,
        house_hot_state=house_hot_state,
        leaderboard=leaderboard,
    )

    passive = PassiveCatUpdater(PassiveNeedsUpdater())
    interaction_applier = InteractionApplier(
        num_shards=settings.engine_num_shards,
        hot_state=hot_state,
        event_log=event_log,
        result_bus=result_bus,
        interaction_service=InteractionService(InteractionResolver(), passive),
        wallets_repository=wallets_repository,
        inventories_repository=inventories_repository,
        leveling_service=leveling_service,
    )

    adoption_applier = CatAdoptionApplier(
        num_shards=settings.engine_num_shards,
        hot_state=hot_state,
        event_log=event_log,
        result_bus=result_bus,
        house_hot_state=house_hot_state,
        houses_repository=houses_repository,
        leveling_service=leveling_service,
    )

    rename_applier = CatRenameApplier(
        num_shards=settings.engine_num_shards,
        hot_state=hot_state,
        event_log=event_log,
        result_bus=result_bus,
    )

    shop_applier = ShopApplier(
        num_shards=settings.engine_num_shards,
        event_log=event_log,
        result_bus=result_bus,
        shop_transaction_service=ShopTransactionService(),
        shop_factory=ShopFactory(),
        wallets_repository=wallets_repository,
        inventories_repository=inventories_repository,
    )

    snapshot_store = LocalFileSnapshotStore(data_dir / "snapshots")

    death_side_effects = DeathSideEffects(
        memorial_repository=memorials_repository,
        notification_bus=notification_bus,
        house_hot_state=house_hot_state,
        houses_repository=houses_repository,
        event_log=event_log,
        num_shards=settings.engine_num_shards,
    )

    admin_patch_applier = AdminCatPatchApplier(
        num_shards=settings.engine_num_shards,
        hot_state=hot_state,
        event_log=event_log,
        result_bus=result_bus,
    )

    admin_kill_applier = AdminKillCatApplier(
        num_shards=settings.engine_num_shards,
        hot_state=hot_state,
        event_log=event_log,
        result_bus=result_bus,
        death_side_effects=death_side_effects,
    )

    admin_silent_readopt_applier = AdminSilentReadoptApplier(
        num_shards=settings.engine_num_shards,
        hot_state=hot_state,
        event_log=event_log,
        result_bus=result_bus,
        profile_repository=profiles_repository,
        snapshot_store=snapshot_store,
        house_hot_state=house_hot_state,
        houses_repository=houses_repository,
    )

    house_creation_applier = HouseCreationApplier(
        num_shards=settings.engine_num_shards,
        house_hot_state=house_hot_state,
        event_log=event_log,
        result_bus=result_bus,
        houses_repository=houses_repository,
    )

    lifecycle_config = LifecycleConfig(
        base_lifespan_days=settings.engine_base_lifespan_days
    )
    processor = TickProcessor(
        passive_updater=passive,
        sleep_watcher=SleepWatcher(SleepStrategy()),
        mood_watcher=MoodWatcher(),
        life_stage_watcher=LifeStageWatcher(lifecycle_config),
        death_watcher=DeathWatcher(lifecycle_config),
    )

    return ShardWorker(
        shard_index=settings.engine_shard_index,
        num_shards=settings.engine_num_shards,
        tick_hz=settings.engine_tick_hz,
        snapshot_every_n_ticks=settings.engine_snapshot_every_n_ticks,
        hot_state=hot_state,
        event_log=event_log,
        snapshot_store=snapshot_store,
        tick_processor=processor,
        interaction_applier=interaction_applier,
        adoption_applier=adoption_applier,
        rename_applier=rename_applier,
        shop_applier=shop_applier,
        admin_patch_applier=admin_patch_applier,
        admin_kill_applier=admin_kill_applier,
        admin_silent_readopt_applier=admin_silent_readopt_applier,
        house_creation_applier=house_creation_applier,
        death_side_effects=death_side_effects,
        notification_bus=notification_bus,
        house_hot_state=house_hot_state,
        leveling_service=leveling_service,
    )
