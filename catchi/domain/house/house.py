from __future__ import annotations
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field


class House(BaseModel):
    model_config = ConfigDict(frozen=True)

    house_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    profile_id: uuid.UUID

    cats: list[uuid.UUID] = Field(default_factory=list)
    max_cat_capacity: int = Field(default=1, ge=1)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )

    def can_add_cat(self) -> bool:
        return len(self.cats) < self.max_cat_capacity

    def add_cat(self, cat_id: uuid.UUID) -> House:
        if not self.can_add_cat():
            raise ValueError("House is full")
        if cat_id in self.cats:
            raise ValueError("Cat already in house")

        return self.model_copy(update={"cats": [*self.cats, cat_id]})

    def remove_cat(self, cat_id: uuid.UUID) -> House:
        if cat_id not in self.cats:
            raise ValueError("Cat not in house")

        return self.model_copy(
            update={"cats": [c for c in self.cats if c != cat_id]}
        )

    def with_capacity(self, capacity: int) -> House:
        if capacity < len(self.cats):
            raise ValueError("capacity cannot be below the current cat count")
        return self.model_copy(update={"max_cat_capacity": capacity})


class HouseFullError(Exception):
    def __init__(self, house_id: uuid.UUID, capacity: int):
        super().__init__(f"House {house_id} is at max capacity ({capacity})")
        self.house_id = house_id
        self.capacity = capacity
