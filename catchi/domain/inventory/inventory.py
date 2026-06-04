from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.food import Food

ITEM_TYPE = Food


class Inventory(BaseModel):
    model_config = ConfigDict(frozen=True)

    inventory_id: uuid.UUID = Field(default_factory=uuid.uuid4)

    items: list[ITEM_TYPE] = Field(default_factory=list)
    max_capacity: int = Field(default=10, ge=1)

    def add_item(self, item: ITEM_TYPE) -> Inventory:
        if len(self.items) >= self.max_capacity:
            raise ValueError("Inventory is full")

        return self.model_copy(update={"items": [*self.items, item]})

    def remove_item(self, item: ITEM_TYPE) -> Inventory:
        if item not in self.items:
            raise ValueError("Item not found in inventory")

        new_items = self.items.copy()
        new_items.remove(item)

        return self.model_copy(update={"items": new_items})

    def find_item(self, item_id: uuid.UUID) -> ITEM_TYPE:
        for item in self.items:
            if item.item_id == item_id:
                return item
        raise ValueError("Item not found in inventory")
