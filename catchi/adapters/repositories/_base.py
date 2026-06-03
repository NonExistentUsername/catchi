from __future__ import annotations

import abc
import json
import uuid
from typing import Callable, Generic, TypeVar

from pydantic import BaseModel

from catchi.adapters.repositories._atomic_write import atomic_write_text

T = TypeVar("T", bound=BaseModel)


class IRepository(abc.ABC, Generic[T]):
    """Port for a single-entity persistence store keyed by the entity's own id."""

    @abc.abstractmethod
    async def get_by_id(self, entity_id: uuid.UUID) -> T:
        """Load an entity by its id. Raises ValueError if not found."""

    @abc.abstractmethod
    async def save(self, entity: T) -> None:
        """Persist an entity (insert or overwrite)."""


class LocalFileRepository(Generic[T]):
    """JSON-file-backed store: one file holding a ``{str(id): model_dump}`` map.

    Writes are crash-safe via ``atomic_write_text``. Concrete repositories supply
    the Pydantic model class and an id accessor; everything else is shared.
    """

    def __init__(
        self,
        file_path: str,
        entity_cls: type[T],
        id_of: Callable[[T], uuid.UUID],
    ):
        self.file_path = file_path
        self._entity_cls = entity_cls
        self._id_of = id_of

    def _read_json_file(self) -> dict:
        try:
            with open(self.file_path, "r") as file:
                return json.load(file)
        except FileNotFoundError:
            return {}

    def _save_json_file(self, data: dict) -> None:
        atomic_write_text(self.file_path, json.dumps(data, indent=4))

    async def get_by_id(self, entity_id: uuid.UUID) -> T:
        data = self._read_json_file()
        raw = data.get(str(entity_id))
        if raw:
            return self._entity_cls(**raw)
        raise ValueError(f"{self._entity_cls.__name__} not found")

    async def save(self, entity: T) -> None:
        data = self._read_json_file()
        data[str(self._id_of(entity))] = entity.model_dump(mode="json")
        self._save_json_file(data)
