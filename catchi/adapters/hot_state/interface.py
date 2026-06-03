import abc
import uuid
from typing import AsyncIterator

from catchi.domain.cat import Cat


class IHotStateCache(abc.ABC):
    @abc.abstractmethod
    async def get(self, cat_id: uuid.UUID) -> Cat | None:
        """Return the current hot state for cat_id, or None if not cached."""

    @abc.abstractmethod
    async def get_many(
        self, cat_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, Cat]:
        """Batch fetch hot state. Missing entries are omitted."""

    @abc.abstractmethod
    async def set(self, cat_id: uuid.UUID, cat: Cat) -> None:
        """Store cat as the new hot state for cat_id."""

    @abc.abstractmethod
    async def delete(self, cat_id: uuid.UUID) -> None:
        """Remove the hot state for cat_id."""

    @abc.abstractmethod
    def iter_keys(self) -> AsyncIterator[uuid.UUID]:
        """Async iterator over all cat_ids currently held in the cache."""
