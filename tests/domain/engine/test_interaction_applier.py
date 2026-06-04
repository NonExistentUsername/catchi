import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog
from catchi.adapters.hot_state import RedisHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.repositories import (
    LocalFileInventoryRepository,
    LocalFileWalletRepository,
)
from catchi.domain.cat import CatFactory
from catchi.domain.engine import InteractionApplier
from catchi.domain.events import InteractionQueued
from catchi.domain.interactions import Pet
from catchi.domain.inventory import Inventory
from catchi.domain.wallet import Wallet

_NUM_SHARDS = 1


class _CrashingInteractionService:
    def apply_interaction(self, *_args, **_kwargs):
        raise RuntimeError("boom")


@pytest.fixture
def applier_factory(redis, tmp_path):
    def _build(interaction_service) -> tuple[InteractionApplier, Wallet, Inventory]:
        wallet = Wallet()
        inventory = Inventory()
        wallets_repo = LocalFileWalletRepository(str(tmp_path / "wallets.json"))
        inventories_repo = LocalFileInventoryRepository(
            str(tmp_path / "inventories.json")
        )

        applier = InteractionApplier(
            num_shards=_NUM_SHARDS,
            hot_state=RedisHotStateCache(redis),
            event_log=RedisStreamEventLog(redis),
            result_bus=RedisInteractionResultBus(redis),
            interaction_service=interaction_service,
            wallets_repository=wallets_repo,
            inventories_repository=inventories_repo,
        )
        return applier, wallet, inventory, wallets_repo, inventories_repo

    return _build


async def test_unexpected_exception_publishes_error_envelope(
    applier_factory,
    redis,
) -> None:
    applier, wallet, inventory, wallets_repo, inventories_repo = applier_factory(
        _CrashingInteractionService()
    )
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    await RedisHotStateCache(redis).set(cat.cat_id, cat)
    await wallets_repo.save(wallet)
    await inventories_repo.save(inventory)

    request_id = uuid.uuid4()
    queued = InteractionQueued(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        interaction=Pet(duration_seconds=1.0),
        wallet_id=wallet.wallet_id,
        inventory_id=inventory.inventory_id,
    )

    with pytest.raises(RuntimeError):
        await applier.handle(queued)

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "error" in result
