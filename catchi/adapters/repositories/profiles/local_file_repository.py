from catchi.adapters.repositories._base import LocalFileRepository
from catchi.adapters.repositories.profiles.interfaces import IProfileRepository
from catchi.domain.profile import Profile


class LocalFileProfileRepository(LocalFileRepository[Profile], IProfileRepository):
    """JSON-backed profile store keyed by `profile_id`.

    Identity lookups scan the stored profiles for a matching linked identity.
    That's O(n) per lookup, which is fine at this scale; a reverse index can be
    introduced later without changing the interface.
    """

    def __init__(self, file_path: str):
        super().__init__(file_path, Profile, lambda profile: profile.profile_id)

    async def get_by_identity(self, provider: str, external_id: str) -> Profile:
        data = self._read_json_file()

        for profile_data in data.values():
            for identity in profile_data.get("identities", []):
                if (
                    identity.get("provider") == provider
                    and identity.get("external_id") == external_id
                ):
                    return Profile(**profile_data)

        raise ValueError("Profile not found")

    async def list_all(self) -> list[Profile]:
        data = self._read_json_file()
        return [Profile(**raw) for raw in data.values()]
