from __future__ import annotations

import logging

from pydantic import TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from catchi.adapters.event_log.interface import IEventLog
from catchi.domain.events import DomainEvent

logger = logging.getLogger(__name__)

_ADAPTER: TypeAdapter = TypeAdapter(DomainEvent)


def _stream_key(shard_index: int) -> str:
    return f"stream:shard:{shard_index}"


class RedisStreamEventLog(IEventLog):
    def __init__(self, redis: Redis, *, maxlen: int | None = None):
        self._redis = redis
        self._maxlen = maxlen

    async def append(self, shard_index: int, event: DomainEvent) -> str:
        payload = _ADAPTER.dump_json(event).decode()
        stream_id = await self._redis.xadd(
            _stream_key(shard_index),
            {"payload": payload},
            maxlen=self._maxlen,
            approximate=True,
        )
        return stream_id.decode() if isinstance(stream_id, bytes) else stream_id

    async def ensure_group(self, shard_index: int, group: str) -> None:
        try:
            await self._redis.xgroup_create(
                _stream_key(shard_index), group, id="0", mkstream=True
            )
        except ResponseError as exc:
            if "BUSYGROUP" in str(exc):
                return
            raise

    async def read_group(
        self,
        shard_index: int,
        group: str,
        consumer: str,
        count: int,
        block_ms: int,
    ) -> list[tuple[str, DomainEvent]]:
        entries = await self._redis.xreadgroup(
            group,
            consumer,
            streams={_stream_key(shard_index): ">"},
            count=count,
            block=block_ms,
        )
        out: list[tuple[str, DomainEvent]] = []
        for _stream, stream_entries in entries or []:
            for raw_id, fields in stream_entries:
                stream_id = self._coerce(raw_id)
                event = self._decode(fields, stream_id)
                if event is None:
                    # Undecodable (legacy) entry — ACK it so it doesn't linger
                    # un-acked in the consumer group's pending list forever.
                    try:
                        await self._redis.xack(
                            _stream_key(shard_index), group, stream_id
                        )
                    except Exception:  # noqa: BLE001
                        logger.warning(
                            "failed to ack skipped event id=%s", stream_id
                        )
                    continue
                out.append((stream_id, event))
        return out

    async def ack(self, shard_index: int, group: str, stream_id: str) -> None:
        await self._redis.xack(_stream_key(shard_index), group, stream_id)

    async def read_after(
        self, shard_index: int, after_id: str, count: int
    ) -> list[tuple[str, DomainEvent]]:
        raw = await self._redis.xrange(
            _stream_key(shard_index), min=f"({after_id}", count=count
        )
        out: list[tuple[str, DomainEvent]] = []
        for sid, fields in raw:
            stream_id = self._coerce(sid)
            event = self._decode(fields, stream_id)
            if event is not None:
                out.append((stream_id, event))
        return out

    @staticmethod
    def _coerce(stream_id) -> str:
        return stream_id.decode() if isinstance(stream_id, bytes) else stream_id

    @staticmethod
    def _decode(fields, stream_id: str | None = None) -> DomainEvent | None:
        """Decode one stream entry, returning None (with a warning) for records
        the current schema can't parse.

        An unparseable entry is almost always a legacy event written by an older
        build (e.g. a pre-`profile_id` house event). Skipping it keeps recovery
        and the worker drain alive instead of letting one stale record wedge the
        whole shard; the consumer ACKs and moves on.
        """
        payload = fields.get(b"payload") or fields.get("payload")
        if isinstance(payload, bytes):
            payload = payload.decode()
        try:
            return _ADAPTER.validate_json(payload)
        except ValidationError:
            logger.warning(
                "skipping undecodable event id=%s — incompatible/legacy payload",
                stream_id,
                exc_info=True,
            )
            return None
