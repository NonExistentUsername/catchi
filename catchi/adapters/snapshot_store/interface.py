import abc
import uuid

from catchi.domain.cat import Cat


class ISnapshotStore(abc.ABC):
    @abc.abstractmethod
    async def save(self, cat: Cat, last_stream_id: str) -> None:
        """Persist a snapshot of cat paired with the last stream id applied."""

    @abc.abstractmethod
    async def load_latest(self, cat_id: uuid.UUID) -> tuple[Cat, str] | None:
        """Load the most recent (cat, last_stream_id) snapshot, or None if absent."""

    @abc.abstractmethod
    async def delete(self, cat_id: uuid.UUID) -> None:
        """Remove the snapshot for cat_id. No-op if absent."""
