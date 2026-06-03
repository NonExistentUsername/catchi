from __future__ import annotations

import uuid
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.events import CatRenameRequested
from catchi.entrypoint.common._engine_request import submit_request


async def rename_cat(
    cat_id: uuid.UUID,
    new_name: str,
    *,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> dict | None:
    """Ask the engine to rename a cat. Returns the engine result dict or None on timeout."""
    return await submit_request(
        lambda request_id: CatRenameRequested(
            cat_id=cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            new_name=new_name,
        ),
        shard_key=cat_id,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )
