from catchi.domain.food import FoodType
from catchi.domain.inventory import Inventory
from catchi.domain.shop.services import ShopTransactionService
from catchi.domain.shop.shop import ItemForSale, Shop
from catchi.domain.wallet import Wallet


def test_buy_item_debits_wallet_and_adds_food_to_inventory() -> None:
    shop = Shop(items_for_sale=[ItemForSale(food_type=FoodType.APPLE, price=3)])
    wallet = Wallet(balance=10)
    inventory = Inventory()

    new_wallet, new_inventory = ShopTransactionService().buy_item(
        shop=shop, wallet=wallet, inventory=inventory, item_index=0
    )

    assert new_wallet.balance == 7
    assert len(new_inventory.items) == 1
    assert new_inventory.items[0].food_type == FoodType.APPLE
