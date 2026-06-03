from __future__ import annotations

import uuid
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.cat import Cat
from catchi.domain.events import AdoptCatRequested
from catchi.domain.house import House, HouseFullError
from catchi.entrypoint.common._engine_request import submit_request


async def register_cat(
    name: str,
    *,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
    house: House | None = None,
) -> Cat | None:
    """Ask the engine to adopt a new cat.

    When `house` is provided, the request is sharded by `house.house_id`
    and the engine enforces `max_cat_capacity` atomically. A full house
    raises `HouseFullError`. Returns the created Cat, or None on
    timeout/error. Legacy callers without a house keep the cat_id-keyed
    flow with no capacity check.
    """
    cat_id = uuid.uuid4()
    shard_key = house.house_id if house is not None else cat_id
    result = await submit_request(
        lambda request_id: AdoptCatRequested(
            house_id=house.house_id if house is not None else None,
            cat_id=cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            name=name,
        ),
        shard_key=shard_key,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )
    if result is None:
        return None
    if "error" in result:
        err = result["error"]
        if isinstance(err, dict) and err.get("code") == "house_full":
            raise HouseFullError(
                house_id=uuid.UUID(err["house_id"]),
                capacity=int(err["capacity"]),
            )
        return None
    if "cat" not in result:
        return None
    return Cat(**result["cat"])
