from __future__ import annotations

import uuid
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.events import BuyItemQueued
from catchi.domain.food import FoodType
from catchi.entrypoint.common._engine_request import submit_request


async def buy_item(
    *,
    cat_id: uuid.UUID,
    food_type: FoodType,
    wallet_id: uuid.UUID,
    inventory_id: uuid.UUID,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> dict | None:
    """Queue a shop purchase to the engine and await its result."""
    return await submit_request(
        lambda request_id: BuyItemQueued(
            cat_id=cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            food_type=food_type,
            wallet_id=wallet_id,
            inventory_id=inventory_id,
        ),
        shard_key=cat_id,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )
