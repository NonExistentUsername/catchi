from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.interaction_bus import IInteractionResultBus


async def submit_request(
    make_event: Callable[[uuid.UUID], Any],
    *,
    shard_key: uuid.UUID,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> dict | None:
    """Append a request event to its shard and await the engine's result.

    `make_event` receives the freshly generated `request_id` and returns the
    domain event to append; `shard_key` selects the shard. Returns the engine's
    result dict, or ``None`` on timeout. Centralizes the request→await protocol
    shared by every engine command (rename, shop, interaction, adoption, admin).
    """
    request_id = uuid.uuid4()
    shard = compute_shard(shard_key, num_shards)
    await event_log.append(shard, make_event(request_id))
    return await result_bus.wait(request_id, timeout_seconds)
