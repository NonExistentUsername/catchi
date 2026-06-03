from __future__ import annotations

import asyncio
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from catchi.adapters.snapshot_store.interface import ISnapshotStore
from catchi.domain.cat import Cat


class LocalFileSnapshotStore(ISnapshotStore):
    def __init__(self, directory: str | Path):
        self._directory = Path(directory)
        self._directory.mkdir(parents=True, exist_ok=True)

    def _path(self, cat_id: uuid.UUID) -> Path:
        return self._directory / f"{cat_id}.json"

    async def save(self, cat: Cat, last_stream_id: str) -> None:
        path = self._path(cat.cat_id)
        payload = {
            "cat": cat.model_dump(mode="json"),
            "last_stream_id": last_stream_id,
            "taken_at": datetime.now(tz=timezone.utc).isoformat(),
        }
        await asyncio.to_thread(
            self._atomic_write, path, json.dumps(payload, indent=2)
        )

    async def load_latest(self, cat_id: uuid.UUID) -> tuple[Cat, str] | None:
        path = self._path(cat_id)
        raw_text = await asyncio.to_thread(self._read_if_exists, path)
        if raw_text is None:
            return None
        raw = json.loads(raw_text)
        return Cat(**raw["cat"]), raw["last_stream_id"]

    async def delete(self, cat_id: uuid.UUID) -> None:
        path = self._path(cat_id)
        await asyncio.to_thread(self._unlink_if_exists, path)

    @staticmethod
    def _unlink_if_exists(path: Path) -> None:
        try:
            path.unlink()
        except FileNotFoundError:
            return

    @staticmethod
    def _read_if_exists(path: Path) -> str | None:
        try:
            return path.read_text()
        except FileNotFoundError:
            return None

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(content)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
