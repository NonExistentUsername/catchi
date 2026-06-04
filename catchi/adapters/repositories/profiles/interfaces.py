import abc

from catchi.adapters.repositories._base import IRepository
from catchi.domain.profile import Profile


class IProfileRepository(IRepository[Profile]):
    @abc.abstractmethod
    async def get_by_identity(self, provider: str, external_id: str) -> Profile:
        """Resolve a profile by a linked external identity. Raises ValueError if not found."""

    @abc.abstractmethod
    async def list_all(self) -> list[Profile]:
        """All stored profiles. Used to (re)build derived indexes like the leaderboard."""
