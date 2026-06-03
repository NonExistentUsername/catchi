from catchi.domain.inventory.inventory import Inventory


class InventoryFactory:
    def __init__(self, max_capacity: int = 10):
        self.max_capacity = max_capacity

    def create_inventory(self) -> Inventory:
        return Inventory(max_capacity=self.max_capacity)
