import abc
import uuid
from typing import Any


class IInteractionResultBus(abc.ABC):
    @abc.abstractmethod
    async def publish(self, request_id: uuid.UUID, payload: dict[str, Any]) -> None:
        """Publish the resolved result for request_id. Overwrites any prior publish."""

    @abc.abstractmethod
    async def wait(
        self, request_id: uuid.UUID, timeout_seconds: float
    ) -> dict[str, Any] | None:
        """Block until a result is available or timeout elapses. Returns None on timeout."""
