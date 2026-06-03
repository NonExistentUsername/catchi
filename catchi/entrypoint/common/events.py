from __future__ import annotations

import logging

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.domain.events import DomainEvent

logger = logging.getLogger(__name__)


async def safe_append(
    event_log: IEventLog,
    event: DomainEvent,
    num_shards: int,
) -> None:
    """Append an event to the log, logging rather than raising on failure.

    Shadow-mode callers must not disrupt the primary file-repo write path.
    """
    try:
        # Prefer house_id (the unified shard key); fall back to cat_id for
        # cat-scoped events that predate house routing. House-only events
        # always carry house_id.
        shard_key = getattr(event, "house_id", None) or getattr(event, "cat_id", None)
        if shard_key is None:
            logger.warning(
                "skipping append for %s — event has neither house_id nor cat_id",
                type(event).__name__,
            )
            return
        shard = compute_shard(shard_key, num_shards)
        await event_log.append(shard, event)
    except Exception:
        logger.warning("failed to append event %s", type(event).__name__, exc_info=True)
