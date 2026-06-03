from typing import TYPE_CHECKING

from catchi.domain.profile.identity import ProfileIdentity, Provider
from catchi.domain.profile.profile import Profile

from catchi.domain.wallet import Wallet, WalletFactory
from catchi.domain.inventory import Inventory, InventoryFactory
from catchi.adapters.repositories.wallets import IWalletRepository
from catchi.adapters.repositories.inventory import IInventoryRepository

if TYPE_CHECKING:
    from catchi.adapters.repositories.profiles import IProfileRepository
else:
    IProfileRepository = object


async def get_profile_by_identity(
    repository: IProfileRepository, provider: Provider, external_id: str
) -> Profile:
    """Resolve a profile by external identity, creating one on first contact."""
    try:
        return await repository.get_by_identity(provider, external_id)
    except ValueError:
        new_profile = Profile(
            identities=[
                ProfileIdentity(provider=provider, external_id=external_id)
            ]
        )
        await repository.save(new_profile)
        return new_profile


async def get_profile_for_telegram(
    repository: IProfileRepository, telegram_id: int
) -> Profile:
    """Edge helper: resolve the profile owning a Telegram account."""
    return await get_profile_by_identity(repository, "telegram", str(telegram_id))


async def get_wallet(
    wallet_repository: IWalletRepository,
    profile_repository: IProfileRepository,
    profile: Profile,
) -> Wallet:
    if not profile.wallet_id:
        wallet = WalletFactory().create_wallet()
        await wallet_repository.save(wallet)
    else:
        try:
            wallet = await wallet_repository.get_by_id(profile.wallet_id)
        except ValueError:
            wallet = WalletFactory().create_wallet()
            await wallet_repository.save(wallet)

    if not profile.wallet_id:
        profile.wallet_id = wallet.wallet_id
        await profile_repository.save(profile)

    return wallet


async def get_inventory(
    inventory_repository: IInventoryRepository,
    profile_repository: IProfileRepository,
    profile: Profile,
) -> Inventory:
    if not profile.inventory_id:
        inventory = InventoryFactory().create_inventory()
        await inventory_repository.save(inventory)
    else:
        try:
            inventory = await inventory_repository.get_by_id(profile.inventory_id)
        except ValueError:
            inventory = InventoryFactory().create_inventory()
            await inventory_repository.save(inventory)

    if not profile.inventory_id:
        profile.inventory_id = inventory.inventory_id
        await profile_repository.save(profile)

    return inventory
