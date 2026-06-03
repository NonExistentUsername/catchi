from __future__ import annotations

import json
import os
import tempfile
import uuid
from typing import Any

from catchi.adapters.repositories.memorials.interfaces import IMemorialRepository
from catchi.domain.memorial import CatMemorial


class LocalFileMemorialRepository(IMemorialRepository):
    """JSON-backed memorial store keyed by profile_id → list of memorials.

    Writes are atomic (tempfile + os.replace) to keep crash-recovery safe.
    """

    def __init__(self, file_path: str):
        self.file_path = file_path

    def _read(self) -> dict[str, list[dict[str, Any]]]:
        try:
            with open(self.file_path, "r") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def _write(self, data: dict[str, list[dict[str, Any]]]) -> None:
        directory = os.path.dirname(self.file_path) or "."
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".memorials.", dir=directory)
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=4)
            os.replace(tmp_path, self.file_path)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    async def add(self, memorial: CatMemorial) -> None:
        data = self._read()
        key = str(memorial.profile_id)
        bucket = data.setdefault(key, [])
        # Idempotency: don't add duplicates if the same death is reapplied.
        if any(m.get("cat_id") == str(memorial.cat_id) for m in bucket):
            return
        bucket.append(memorial.model_dump(mode="json"))
        self._write(data)

    async def list_for(self, profile_id: uuid.UUID) -> list[CatMemorial]:
        data = self._read()
        bucket = data.get(str(profile_id), [])
        return [CatMemorial(**raw) for raw in bucket]

    async def get(
        self, profile_id: uuid.UUID, cat_id: uuid.UUID
    ) -> CatMemorial | None:
        for memorial in await self.list_for(profile_id):
            if memorial.cat_id == cat_id:
                return memorial
        return None
