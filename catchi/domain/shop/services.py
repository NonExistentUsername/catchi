from catchi.domain.food import Food, FoodFactory
from catchi.domain.inventory import Inventory
from catchi.domain.shop.shop import ItemForSale, Shop
from catchi.domain.wallet import Wallet


class ShopTransactionService:
    def get_item_for_sale(self, shop: Shop, item_index: int) -> ItemForSale:
        if item_index < 0 or item_index >= len(shop.items_for_sale):
            raise ValueError("Invalid item index")

        return shop.items_for_sale[item_index]

    def buy_item(
        self,
        shop: Shop,
        wallet: Wallet,
        inventory: Inventory,
        item_index: int,
    ) -> tuple[Wallet, Inventory]:
        item_for_sale = self.get_item_for_sale(shop, item_index)

        new_wallet = wallet.subtract(item_for_sale.price)

        # Add the food item to the inventory
        food_item = FoodFactory().create_food(item_for_sale.food_type)
        new_inventory = inventory.add_item(food_item)

        return new_wallet, new_inventory
