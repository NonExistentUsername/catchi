from __future__ import annotations

import uuid
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog
from catchi.adapters.hot_state import CatReadAdapter, IHotStateCache
from catchi.adapters.repositories import ICatRepository
from catchi.domain.cat import Cat
from catchi.domain.events import AdoptedCat
from catchi.entrypoint.common.events import safe_append


async def resolve_cat(
    cat_id: uuid.UUID,
    *,
    cat_read_adapter: CatReadAdapter,
    cats_repository: ICatRepository,
    hot_state_cache: IHotStateCache,
    event_log: IEventLog,
    num_shards: int,
) -> Cat | None:
    """Hot-state first; legacy file repo as one-shot lift into hot state."""
    cat = await cat_read_adapter.get(cat_id)
    if cat is not None:
        return cat
    try:
        legacy = await cats_repository.get_by_id(cat_id)
    except ValueError:
        return None
    await hot_state_cache.set(cat_id, legacy)
    await safe_append(
        event_log,
        AdoptedCat(cat_id=cat_id, at=datetime.now(tz=timezone.utc), cat=legacy),
        num_shards,
    )
    return legacy
