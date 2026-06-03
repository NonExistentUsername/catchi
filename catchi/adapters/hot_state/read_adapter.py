from __future__ import annotations

import uuid
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state.interface import IHotStateCache
from catchi.adapters.snapshot_store import ISnapshotStore
from catchi.domain.cat import Cat, PassiveCatUpdater
from catchi.domain.engine import apply_event


class CatReadAdapter:
    """Cache-first read path for Cat, with snapshot+replay fallback on cache miss."""

    def __init__(
        self,
        cache: IHotStateCache,
        snapshots: ISnapshotStore,
        event_log: IEventLog,
        passive_updater: PassiveCatUpdater,
        num_shards: int,
    ):
        self._cache = cache
        self._snapshots = snapshots
        self._event_log = event_log
        self._passive_updater = passive_updater
        self._num_shards = num_shards

    async def get(self, cat_id: uuid.UUID) -> Cat | None:
        cached = await self._cache.get(cat_id)
        if cached is not None:
            return self._passive_updater.update_cat(
                cached, datetime.now(tz=timezone.utc)
            )

        return await self._recover(cat_id)

    async def _recover(self, cat_id: uuid.UUID) -> Cat | None:
        loaded = await self._snapshots.load_latest(cat_id)
        if loaded is None:
            return None

        cat, last_stream_id = loaded
        shard = compute_shard(cat_id, self._num_shards)
        events = await self._event_log.read_after(shard, last_stream_id, count=10_000)

        for _, event in events:
            # Stream now also carries house-scoped events (HouseCreated etc.)
            # that have no cat_id — skip them during cat replay.
            event_cat_id = getattr(event, "cat_id", None)
            if event_cat_id is None or event_cat_id != cat_id:
                continue
            cat = apply_event(cat, event)

        if cat is None:
            return None
        cat = self._passive_updater.update_cat(cat, datetime.now(tz=timezone.utc))
        await self._cache.set(cat_id, cat)
        return cat
