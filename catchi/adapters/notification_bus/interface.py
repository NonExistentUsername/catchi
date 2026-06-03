from __future__ import annotations

import abc
import uuid
from typing import AsyncIterator, Literal

from pydantic import BaseModel, ConfigDict

NotificationKind = Literal[
    "life_stage_advanced",
    "cat_died",
    "profile_leveled_up",
    "house_capacity_unlocked",
]


class LifecycleNotification(BaseModel):
    """A user-facing notification emitted by the engine for the bot to deliver.

    Addressed by `profile_id` (platform-agnostic). Each platform's delivery
    listener resolves the profile's identity for *its* provider and delivers
    only if the profile is linked to that platform.
    """

    model_config = ConfigDict(frozen=True)

    kind: NotificationKind
    profile_id: uuid.UUID
    cat_name: str
    breed: str

    # Stage-advance fields:
    previous_stage: str | None = None
    new_stage: str | None = None

    # Death fields:
    lifespan_seconds: float | None = None
    cause: str | None = None

    # Level-up fields (cat_name/breed carry the cat whose care triggered it):
    new_level: int | None = None
    total_xp: int | None = None

    # Capacity-unlock field:
    new_capacity: int | None = None


class INotificationBus(abc.ABC):
    """Pubsub-style fan-out from the engine worker to the Telegram bot.

    Pubsub semantics intentionally don't queue: if the bot is offline the
    notification is dropped. That's acceptable for cosmetic, time-sensitive
    notifications — durability lives in the event log, which is the source
    of truth for lifecycle facts.
    """

    @abc.abstractmethod
    async def publish(self, notification: LifecycleNotification) -> None: ...

    @abc.abstractmethod
    def subscribe(self) -> AsyncIterator[LifecycleNotification]: ...
