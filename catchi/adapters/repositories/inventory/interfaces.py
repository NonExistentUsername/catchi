from catchi.adapters.repositories._base import IRepository
from catchi.domain.inventory import Inventory


class IInventoryRepository(IRepository[Inventory]):
    pass
