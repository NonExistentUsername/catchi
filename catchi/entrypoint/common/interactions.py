from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.events import InteractionQueued
from catchi.domain.interactions import Brush, GiveWater, Interaction, Pet, Play
from catchi.entrypoint.common._engine_request import submit_request


INTERACTION_DEFAULTS: dict[str, Callable[[], Interaction]] = {
    "pet": lambda: Pet(duration_seconds=10.0),
    "water": lambda: GiveWater(amount=0.5),
    "play": lambda: Play(duration_seconds=15.0),
    "brush": lambda: Brush(duration_seconds=8.0),
}


async def send_interaction(
    cat_id: uuid.UUID,
    interaction: Interaction,
    *,
    wallet_id: uuid.UUID,
    inventory_id: uuid.UUID,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
    profile_id: uuid.UUID | None = None,
) -> dict | None:
    return await submit_request(
        lambda request_id: InteractionQueued(
            cat_id=cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            interaction=interaction,
            wallet_id=wallet_id,
            inventory_id=inventory_id,
            profile_id=profile_id,
        ),
        shard_key=cat_id,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )
