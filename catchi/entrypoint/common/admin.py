from __future__ import annotations

import uuid
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.domain.admin import AdminCatPatch
from catchi.domain.events import (
    AdminCatPatchRequested,
    AdminKillCatRequested,
    AdminSilentReadoptRequested,
)
from catchi.entrypoint.common._engine_request import submit_request


async def admin_patch_cat(
    cat_id: uuid.UUID,
    patch: AdminCatPatch,
    *,
    actor_telegram_id: int,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> dict | None:
    """Ask the engine to apply an admin patch. Returns engine result dict or None on timeout."""
    return await submit_request(
        lambda request_id: AdminCatPatchRequested(
            cat_id=cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            actor_telegram_id=actor_telegram_id,
            patch=patch,
        ),
        shard_key=cat_id,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )


async def admin_kill_cat(
    cat_id: uuid.UUID,
    *,
    silent: bool,
    actor_telegram_id: int,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> dict | None:
    """Ask the engine to force-kill a cat. Returns engine result dict or None on timeout."""
    return await submit_request(
        lambda request_id: AdminKillCatRequested(
            cat_id=cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            actor_telegram_id=actor_telegram_id,
            silent=silent,
        ),
        shard_key=cat_id,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )


async def admin_silent_readopt(
    target_telegram_id: int,
    *,
    name: str = "Whiskers",
    purge_old: bool = True,
    actor_telegram_id: int,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> dict | None:
    """Ask the engine to silently replace a user's cat. Returns engine result dict or None on timeout."""
    new_cat_id = uuid.uuid4()
    return await submit_request(
        lambda request_id: AdminSilentReadoptRequested(
            cat_id=new_cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            actor_telegram_id=actor_telegram_id,
            target_telegram_id=target_telegram_id,
            name=name,
            purge_old=purge_old,
        ),
        shard_key=new_cat_id,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )
