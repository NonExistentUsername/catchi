from catchi.adapters.repositories._base import IRepository
from catchi.domain.wallet import Wallet


class IWalletRepository(IRepository[Wallet]):
    pass
