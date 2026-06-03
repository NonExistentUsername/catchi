from pathlib import Path
from uuid import uuid4

import pytest

from catchi.adapters.repositories import LocalFileInventoryRepository
from catchi.domain.food import FoodFactory, FoodType
from catchi.domain.inventory import Inventory


@pytest.fixture
def repo(tmp_path: Path) -> LocalFileInventoryRepository:
    return LocalFileInventoryRepository(str(tmp_path / "inventories.json"))


async def test_save_and_get_roundtrip(repo: LocalFileInventoryRepository) -> None:
    food = FoodFactory().create_food(FoodType.FISH)
    inventory = Inventory().add_item(food)
    await repo.save(inventory)

    fetched = await repo.get_by_id(inventory.inventory_id)

    assert fetched.inventory_id == inventory.inventory_id
    assert len(fetched.items) == 1


async def test_get_missing_raises(repo: LocalFileInventoryRepository) -> None:
    with pytest.raises(ValueError, match="Inventory not found"):
        await repo.get_by_id(uuid4())
