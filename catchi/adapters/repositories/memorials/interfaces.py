from __future__ import annotations

import abc
import uuid

from catchi.domain.memorial import CatMemorial


class IMemorialRepository(abc.ABC):
    @abc.abstractmethod
    async def add(self, memorial: CatMemorial) -> None: ...

    @abc.abstractmethod
    async def list_for(self, profile_id: uuid.UUID) -> list[CatMemorial]: ...

    @abc.abstractmethod
    async def get(
        self, profile_id: uuid.UUID, cat_id: uuid.UUID
    ) -> CatMemorial | None: ...
