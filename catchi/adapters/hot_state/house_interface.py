import abc
import uuid

from catchi.domain.house import House


class IHouseHotStateCache(abc.ABC):
    @abc.abstractmethod
    async def get(self, house_id: uuid.UUID) -> House | None:
        """Return the current hot state for house_id, or None if not cached."""

    @abc.abstractmethod
    async def set(self, house_id: uuid.UUID, house: House) -> None:
        """Store house as the new hot state for house_id."""

    @abc.abstractmethod
    async def delete(self, house_id: uuid.UUID) -> None:
        """Remove the hot state for house_id."""
