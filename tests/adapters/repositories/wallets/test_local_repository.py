from pathlib import Path
from uuid import uuid4

import pytest

from catchi.adapters.repositories import LocalFileWalletRepository
from catchi.domain.wallet import Wallet


@pytest.fixture
def repo(tmp_path: Path) -> LocalFileWalletRepository:
    return LocalFileWalletRepository(str(tmp_path / "wallets.json"))


async def test_save_and_get_roundtrip(repo: LocalFileWalletRepository) -> None:
    wallet = Wallet(balance=50)
    await repo.save(wallet)

    fetched = await repo.get_by_id(wallet.wallet_id)

    assert fetched.wallet_id == wallet.wallet_id
    assert fetched.balance == 50


async def test_get_missing_raises(repo: LocalFileWalletRepository) -> None:
    with pytest.raises(ValueError, match="Wallet not found"):
        await repo.get_by_id(uuid4())


async def test_save_overwrites(repo: LocalFileWalletRepository) -> None:
    wallet = Wallet(balance=10)
    await repo.save(wallet)
    await repo.save(wallet.add(5))

    fetched = await repo.get_by_id(wallet.wallet_id)
    assert fetched.balance == 15
