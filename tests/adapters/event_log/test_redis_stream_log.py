import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog
from catchi.domain.events import InteractionQueued, WentToSleep
from catchi.domain.interactions import Pet


@pytest.fixture
def log(redis) -> RedisStreamEventLog:
    return RedisStreamEventLog(redis)


def _queued(cat_id: uuid.UUID) -> InteractionQueued:
    return InteractionQueued(
        cat_id=cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        interaction=Pet(duration_seconds=3.0),
        wallet_id=uuid.uuid4(),
        inventory_id=uuid.uuid4(),
    )


async def test_append_returns_stream_id(log) -> None:
    stream_id = await log.append(0, _queued(uuid.uuid4()))
    assert "-" in stream_id


async def test_read_after_returns_events_after_id(log) -> None:
    first_id = await log.append(0, _queued(uuid.uuid4()))
    await log.append(0, _queued(uuid.uuid4()))
    await log.append(0, _queued(uuid.uuid4()))

    remaining = await log.read_after(0, first_id, count=10)

    assert len(remaining) == 2
    for _sid, event in remaining:
        assert isinstance(event, InteractionQueued)


async def test_read_group_and_ack(log) -> None:
    await log.ensure_group(0, "engine")
    await log.append(0, _queued(uuid.uuid4()))

    batch = await log.read_group(0, "engine", "worker-1", count=10, block_ms=50)
    assert len(batch) == 1

    sid, _event = batch[0]
    await log.ack(0, "engine", sid)

    second_read = await log.read_group(0, "engine", "worker-1", count=10, block_ms=50)
    assert second_read == []


async def test_ensure_group_idempotent(log) -> None:
    await log.ensure_group(0, "engine")
    await log.ensure_group(0, "engine")


async def test_mixed_event_types_roundtrip(log) -> None:
    cat_id = uuid.uuid4()
    await log.append(0, _queued(cat_id))
    await log.append(0, WentToSleep(cat_id=cat_id, at=datetime.now(tz=timezone.utc)))

    events = await log.read_after(0, "0", count=10)
    types = {type(e).__name__ for _sid, e in events}
    assert types == {"InteractionQueued", "WentToSleep"}


async def _inject_raw(redis, shard: int, payload: str) -> None:
    """Write a raw stream entry, bypassing the typed `append` path — simulates a
    record an older/newer build wrote that the current schema can't parse."""
    await redis.xadd("stream:shard:0", {"payload": payload})


async def test_read_after_skips_undecodable_legacy_entry(log, redis) -> None:
    await _inject_raw(redis, 0, '{"event_type": "GoneFromSchema", "x": 1}')
    await log.append(0, _queued(uuid.uuid4()))

    events = await log.read_after(0, "0", count=10)

    # The bad entry is silently dropped; the good one still comes through.
    assert len(events) == 1
    assert isinstance(events[0][1], InteractionQueued)


async def test_read_group_skips_and_acks_undecodable_entry(log, redis) -> None:
    await log.ensure_group(0, "engine")
    await _inject_raw(redis, 0, '{"event_type": "GoneFromSchema", "x": 1}')
    await log.append(0, _queued(uuid.uuid4()))

    batch = await log.read_group(0, "engine", "worker-1", count=10, block_ms=50)

    # Only the decodable event is handed to the worker.
    assert len(batch) == 1
    assert isinstance(batch[0][1], InteractionQueued)
    await log.ack(0, "engine", batch[0][0])

    # The skipped entry must have been ACKed too — nothing lingers in the
    # consumer group's pending list (otherwise it would leak forever).
    pending = await redis.xpending("stream:shard:0", "engine")
    pending_count = pending["pending"] if isinstance(pending, dict) else pending[0]
    assert pending_count == 0
