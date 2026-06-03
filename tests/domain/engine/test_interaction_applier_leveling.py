import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from catchi.adapters.event_log import RedisStreamEventLog
from catchi.adapters.hot_state import RedisHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.notification_bus import LifecycleNotification
from catchi.adapters.repositories import (
    LocalFileInventoryRepository,
    LocalFileProfileRepository,
    LocalFileWalletRepository,
)
from catchi.domain.cat import CatFactory
from catchi.domain.engine import InteractionApplier
from catchi.domain.events import InteractionQueued
from catchi.domain.interactions import Pet
from catchi.domain.inventory import Inventory
from catchi.domain.leveling import ProfileLevel
from catchi.domain.leveling.curve import BASE_XP_PER_LEVEL
from catchi.domain.profile import Profile
from catchi.domain.reactions import CatRefusedPetting, Petted
from catchi.domain.services.interaction_service import InteractionResult
from catchi.domain.services.profile_leveling_service import ProfileLevelingService
from catchi.domain.wallet import Wallet

_NUM_SHARDS = 1
_PROFILE_ID = uuid.uuid4()


class _StubInteractionService:
    """Returns a fixed reaction so the leveling path is deterministic."""

    def __init__(self, reaction) -> None:
        self._reaction = reaction

    def apply_interaction(self, cat, interaction, wallet, inventory, now):
        return InteractionResult(
            cat=cat,
            wallet=wallet,
            inventory=inventory,
            reaction=self._reaction,
            trace=SimpleNamespace(mood="content"),
        )


class _CapturingNotificationBus:
    def __init__(self) -> None:
        self.published: list[LifecycleNotification] = []

    async def publish(self, notification: LifecycleNotification) -> None:
        self.published.append(notification)

    def subscribe(self):  # pragma: no cover - unused in these tests
        raise NotImplementedError


@pytest.fixture
def leveling_applier(redis, tmp_path):
    async def _build(reaction, *, starting_xp: int):
        wallet = Wallet()
        inventory = Inventory()
        wallets_repo = LocalFileWalletRepository(str(tmp_path / "wallets.json"))
        inventories_repo = LocalFileInventoryRepository(
            str(tmp_path / "inventories.json")
        )
        profiles_repo = LocalFileProfileRepository(str(tmp_path / "profiles.json"))
        notifications = _CapturingNotificationBus()
        event_log = RedisStreamEventLog(redis)

        await wallets_repo.save(wallet)
        await inventories_repo.save(inventory)
        await profiles_repo.save(
            Profile(
                profile_id=_PROFILE_ID,
                level=ProfileLevel(total_xp=starting_xp),
            )
        )

        leveling = ProfileLevelingService(
            num_shards=_NUM_SHARDS,
            profiles_repository=profiles_repo,
            event_log=event_log,
            notification_bus=notifications,
        )
        applier = InteractionApplier(
            num_shards=_NUM_SHARDS,
            hot_state=RedisHotStateCache(redis),
            event_log=event_log,
            result_bus=RedisInteractionResultBus(redis),
            interaction_service=_StubInteractionService(reaction),
            wallets_repository=wallets_repo,
            inventories_repository=inventories_repo,
            leveling_service=leveling,
        )

        cat = CatFactory().create_cat(name="Mochi", seed=1)
        await RedisHotStateCache(redis).set(cat.cat_id, cat)

        return applier, cat, wallet, inventory, profiles_repo, notifications

    return _build


async def _queue(redis, applier, cat, wallet, inventory):
    request_id = uuid.uuid4()
    queued = InteractionQueued(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        interaction=Pet(duration_seconds=1.0),
        wallet_id=wallet.wallet_id,
        inventory_id=inventory.inventory_id,
        profile_id=_PROFILE_ID,
    )
    await applier.handle(queued)
    return await RedisInteractionResultBus(redis).wait(request_id, timeout_seconds=1)


async def test_successful_interaction_grants_xp_and_levels_up(
    leveling_applier, redis
) -> None:
    applier, cat, wallet, inventory, profiles_repo, notifications = (
        await leveling_applier(
            Petted(happiness_increase=0.1), starting_xp=BASE_XP_PER_LEVEL - 1
        )
    )

    result = await _queue(redis, applier, cat, wallet, inventory)

    assert result["level"] == 2
    assert result["leveled_up"] is True
    assert result["total_xp"] == BASE_XP_PER_LEVEL + 1  # 19 + 2 (Pet xp)

    persisted = await profiles_repo.get_by_id(_PROFILE_ID)
    assert persisted.level.level == 2

    assert len(notifications.published) == 1
    assert notifications.published[0].kind == "profile_leveled_up"
    assert notifications.published[0].new_level == 2


async def test_successful_interaction_below_threshold_does_not_level_up(
    leveling_applier, redis
) -> None:
    applier, cat, wallet, inventory, profiles_repo, notifications = (
        await leveling_applier(Petted(happiness_increase=0.1), starting_xp=0)
    )

    result = await _queue(redis, applier, cat, wallet, inventory)

    assert result["level"] == 1
    assert result["leveled_up"] is False
    assert result["total_xp"] == 2
    assert notifications.published == []


async def test_failed_interaction_grants_no_xp(leveling_applier, redis) -> None:
    applier, cat, wallet, inventory, profiles_repo, notifications = (
        await leveling_applier(
            CatRefusedPetting(happiness_decrease=0.1), starting_xp=0
        )
    )

    result = await _queue(redis, applier, cat, wallet, inventory)

    assert result["level"] is None
    assert result["leveled_up"] is False
    persisted = await profiles_repo.get_by_id(_PROFILE_ID)
    assert persisted.level.total_xp == 0
    assert notifications.published == []
