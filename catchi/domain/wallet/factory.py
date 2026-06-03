from catchi.domain.wallet.wallet import Wallet


class WalletFactory:
    def __init__(self, starting_balance: int = 100):
        self.starting_balance = starting_balance

    def create_wallet(self) -> Wallet:
        return Wallet(balance=self.starting_balance)
