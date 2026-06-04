from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from redis.asyncio import Redis

from catchi.adapters.event_log import IEventLog, RedisStreamEventLog
from catchi.adapters.hot_state import (
    CatReadAdapter,
    IHotStateCache,
    IHouseHotStateCache,
    RedisHotStateCache,
    RedisHouseHotStateCache,
)
from catchi.adapters.interaction_bus import (
    IInteractionResultBus,
    RedisInteractionResultBus,
)
from catchi.adapters.leaderboard import ILeaderboard, RedisLeaderboard
from catchi.adapters.repositories import (
    ICatRepository,
    IHouseRepository,
    IInventoryRepository,
    IMemorialRepository,
    IProfileRepository,
    IWalletRepository,
    LocalFileCatRepository,
    LocalFileHouseRepository,
    LocalFileInventoryRepository,
    LocalFileMemorialRepository,
    LocalFileProfileRepository,
    LocalFileWalletRepository,
)
from catchi.adapters.snapshot_store import ISnapshotStore, LocalFileSnapshotStore
from catchi.config import settings
from catchi.domain.cat import PassiveCatUpdater
from catchi.domain.needs import PassiveNeedsUpdater


@dataclass(frozen=True)
class EntrypointDeps:
    data_dir: Path
    cats_repository: ICatRepository
    profiles_repository: IProfileRepository
    wallets_repository: IWalletRepository
    inventories_repository: IInventoryRepository
    memorials_repository: IMemorialRepository
    houses_repository: IHouseRepository
    cat_updater: PassiveCatUpdater
    redis_client: Redis
    event_log: IEventLog
    hot_state_cache: IHotStateCache
    house_hot_state_cache: IHouseHotStateCache
    snapshot_store: ISnapshotStore
    interaction_result_bus: IInteractionResultBus
    cat_read_adapter: CatReadAdapter
    leaderboard: ILeaderboard


def build_entrypoint_deps() -> EntrypointDeps:
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    cats_repository = LocalFileCatRepository(str(data_dir / "cats.json"))
    profiles_repository = LocalFileProfileRepository(str(data_dir / "profiles.json"))
    wallets_repository = LocalFileWalletRepository(str(data_dir / "wallets.json"))
    inventories_repository = LocalFileInventoryRepository(
        str(data_dir / "inventories.json")
    )
    memorials_repository = LocalFileMemorialRepository(str(data_dir / "memorials.json"))
    houses_repository = LocalFileHouseRepository(str(data_dir / "houses.json"))

    cat_updater = PassiveCatUpdater(needs_updater=PassiveNeedsUpdater())

    redis_client: Redis = Redis.from_url(settings.redis_url, decode_responses=False)
    event_log = RedisStreamEventLog(redis_client, maxlen=settings.engine_stream_maxlen)
    hot_state_cache = RedisHotStateCache(redis_client)
    house_hot_state_cache = RedisHouseHotStateCache(redis_client)
    snapshot_store = LocalFileSnapshotStore(data_dir / "snapshots")
    interaction_result_bus = RedisInteractionResultBus(redis_client)
    leaderboard = RedisLeaderboard(redis_client)
    cat_read_adapter = CatReadAdapter(
        cache=hot_state_cache,
        snapshots=snapshot_store,
        event_log=event_log,
        passive_updater=cat_updater,
        num_shards=settings.engine_num_shards,
    )

    return EntrypointDeps(
        data_dir=data_dir,
        cats_repository=cats_repository,
        profiles_repository=profiles_repository,
        wallets_repository=wallets_repository,
        inventories_repository=inventories_repository,
        memorials_repository=memorials_repository,
        houses_repository=houses_repository,
        cat_updater=cat_updater,
        redis_client=redis_client,
        event_log=event_log,
        hot_state_cache=hot_state_cache,
        house_hot_state_cache=house_hot_state_cache,
        snapshot_store=snapshot_store,
        interaction_result_bus=interaction_result_bus,
        cat_read_adapter=cat_read_adapter,
        leaderboard=leaderboard,
    )
