from catchi.adapters.repositories._base import LocalFileRepository
from catchi.adapters.repositories.wallets.interfaces import IWalletRepository
from catchi.domain.wallet import Wallet


class LocalFileWalletRepository(LocalFileRepository[Wallet], IWalletRepository):
    def __init__(self, file_path: str):
        super().__init__(file_path, Wallet, lambda wallet: wallet.wallet_id)
