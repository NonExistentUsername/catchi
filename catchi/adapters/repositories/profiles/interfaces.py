import abc

from catchi.adapters.repositories._base import IRepository
from catchi.domain.profile import Profile


class IProfileRepository(IRepository[Profile]):
    @abc.abstractmethod
    async def get_by_identity(self, provider: str, external_id: str) -> Profile:
        """Resolve a profile by a linked external identity. Raises ValueError if not found."""
