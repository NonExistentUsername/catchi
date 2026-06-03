import abc

from catchi.domain.events import DomainEvent


class IEventLog(abc.ABC):
    @abc.abstractmethod
    async def append(self, shard_index: int, event: DomainEvent) -> str:
        """Append an event to the shard's log. Returns the assigned stream id."""

    @abc.abstractmethod
    async def ensure_group(self, shard_index: int, group: str) -> None:
        """Create the consumer group for a shard if it does not yet exist."""

    @abc.abstractmethod
    async def read_group(
        self,
        shard_index: int,
        group: str,
        consumer: str,
        count: int,
        block_ms: int,
    ) -> list[tuple[str, DomainEvent]]:
        """Read undelivered entries for the consumer. Returns (stream_id, event) pairs."""

    @abc.abstractmethod
    async def ack(self, shard_index: int, group: str, stream_id: str) -> None:
        """Acknowledge that the consumer has finished processing stream_id."""

    @abc.abstractmethod
    async def read_after(
        self, shard_index: int, after_id: str, count: int
    ) -> list[tuple[str, DomainEvent]]:
        """Read events after a known stream id; used for snapshot-based replay."""
