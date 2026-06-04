from catchi.adapters.repositories._base import LocalFileRepository
from catchi.adapters.repositories.inventory.interfaces import IInventoryRepository
from catchi.domain.inventory import Inventory


class LocalFileInventoryRepository(
    LocalFileRepository[Inventory], IInventoryRepository
):
    def __init__(self, file_path: str):
        super().__init__(file_path, Inventory, lambda inv: inv.inventory_id)
