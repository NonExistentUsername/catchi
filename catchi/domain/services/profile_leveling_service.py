from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.leaderboard import ILeaderboard
from catchi.adapters.notification_bus import INotificationBus, LifecycleNotification
from catchi.adapters.repositories import IProfileRepository
from catchi.adapters.repositories.houses import IHouseRepository
from catchi.domain.events import HouseCapacityIncreased, ProfileLeveledUp
from catchi.domain.house import House
from catchi.domain.leveling import house_capacity_for_level
from catchi.domain.profile import Profile

if TYPE_CHECKING:
    # Imported lazily: the hot_state package pulls in domain.engine, which
    # imports this module — a runtime import here would be circular.
    from catchi.adapters.hot_state.house_interface import IHouseHotStateCache

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExperienceGrant:
    """Result of awarding XP — the profile's level/XP after the grant."""

    level: int
    total_xp: int
    levels_gained: int


class ProfileLevelingService:
    """Grants account-wide XP and emits the level-up fact + notification.

    Concentrates the leveling side-effect so the interaction / adoption /
    lifecycle call sites stay thin. Resolving the owner's `profile_id` is the
    caller's job — every call site already has it cheaply (on the interaction
    event, or via the House aggregate).

    On a level-up it appends a `ProfileLeveledUp` fact (routed onto the
    triggering cat/house shard, for auditability) and publishes a best-effort
    `profile_leveled_up` notification. Both side-effects are guarded — a failure
    to log or notify never blocks the XP grant itself.
    """

    def __init__(
        self,
        *,
        num_shards: int,
        profiles_repository: IProfileRepository,
        event_log: IEventLog,
        notification_bus: INotificationBus | None = None,
        houses_repository: IHouseRepository | None = None,
        house_hot_state: IHouseHotStateCache | None = None,
        leaderboard: ILeaderboard | None = None,
    ):
        self._num_shards = num_shards
        self._profiles = profiles_repository
        self._event_log = event_log
        self._notification_bus = notification_bus
        self._houses = houses_repository
        self._house_hot_state = house_hot_state
        self._leaderboard = leaderboard

    async def award_experience(
        self,
        *,
        profile_id: uuid.UUID,
        amount: int,
        cat_id: uuid.UUID,
        at: datetime,
        cat_name: str,
        breed: str,
        house_id: uuid.UUID | None = None,
    ) -> ExperienceGrant | None:
        if amount <= 0:
            return None
        try:
            profile = await self._profiles.get_by_id(profile_id)
        except ValueError:
            logger.warning(
                "leveling: no profile for profile_id=%s — skipping xp grant",
                profile_id,
            )
            return None

        new_profile, levels_gained = profile.gain_experience(amount)
        if new_profile is not profile:
            await self._profiles.save(new_profile)
            await self._update_leaderboard(new_profile)

        if levels_gained > 0:
            await self._emit_level_up(
                new_profile,
                cat_id=cat_id,
                house_id=house_id,
                at=at,
                cat_name=cat_name,
                breed=breed,
            )
            await self._maybe_unlock_capacity(new_profile, at=at)

        return ExperienceGrant(
            level=new_profile.level.level,
            total_xp=new_profile.level.total_xp,
            levels_gained=levels_gained,
        )

    async def _update_leaderboard(self, profile: Profile) -> None:
        """Reflect the new XP total on the leaderboard (best-effort)."""
        if self._leaderboard is None:
            return
        try:
            await self._leaderboard.upsert(
                profile.profile_id,
                profile.level.total_xp,
                profile.username,
            )
        except Exception:  # noqa: BLE001 — the index must never block the grant
            logger.warning(
                "leveling: failed to update leaderboard profile_id=%s",
                profile.profile_id,
                exc_info=True,
            )

    async def _emit_level_up(
        self,
        profile: Profile,
        *,
        cat_id: uuid.UUID,
        house_id: uuid.UUID | None,
        at: datetime,
        cat_name: str,
        breed: str,
    ) -> None:
        route_key = house_id if house_id is not None else cat_id
        shard = compute_shard(route_key, self._num_shards)
        try:
            await self._event_log.append(
                shard,
                ProfileLeveledUp(
                    cat_id=cat_id,
                    house_id=house_id,
                    at=at,
                    profile_id=profile.profile_id,
                    new_level=profile.level.level,
                    total_xp=profile.level.total_xp,
                ),
            )
        except Exception:  # noqa: BLE001 — auditing must never block the grant
            logger.warning(
                "leveling: failed to append ProfileLeveledUp profile_id=%s",
                profile.profile_id,
                exc_info=True,
            )

        if self._notification_bus is None:
            return
        try:
            await self._notification_bus.publish(
                LifecycleNotification(
                    kind="profile_leveled_up",
                    profile_id=profile.profile_id,
                    cat_name=cat_name,
                    breed=breed,
                    new_level=profile.level.level,
                    total_xp=profile.level.total_xp,
                )
            )
        except Exception:  # noqa: BLE001 — best-effort, pubsub is lossy by design
            logger.warning(
                "leveling: failed to publish level-up notification profile_id=%s",
                profile.profile_id,
                exc_info=True,
            )
        logger.info(
            "leveling: profile_id=%s reached level=%s (total_xp=%s)",
            profile.profile_id,
            profile.level.level,
            profile.level.total_xp,
        )

    async def _maybe_unlock_capacity(self, profile: Profile, *, at: datetime) -> None:
        """Bump the owner's house capacity if the new level unlocked a slot.

        Idempotent: only grows capacity (`< target` guard), so re-applying a
        level-up or jumping past several thresholds at once lands the right value.
        """
        if (
            self._houses is None
            or self._house_hot_state is None
            or profile.house_id is None
        ):
            return
        target = house_capacity_for_level(profile.level.level)
        house = await self._read_house(profile.house_id)
        if house is None or house.max_cat_capacity >= target:
            return

        new_house = house.with_capacity(target)
        try:
            await self._house_hot_state.set(new_house.house_id, new_house)
            await self._houses.save(new_house)
        except Exception:  # noqa: BLE001
            logger.warning(
                "leveling: failed to persist capacity bump for house=%s",
                house.house_id,
                exc_info=True,
            )
            return

        shard = compute_shard(new_house.house_id, self._num_shards)
        try:
            await self._event_log.append(
                shard,
                HouseCapacityIncreased(
                    house_id=new_house.house_id,
                    at=at,
                    profile_id=profile.profile_id,
                    new_capacity=target,
                    triggered_by_level=profile.level.level,
                ),
            )
        except Exception:  # noqa: BLE001
            logger.warning(
                "leveling: failed to append HouseCapacityIncreased house=%s",
                new_house.house_id,
                exc_info=True,
            )

        logger.info(
            "leveling: profile_id=%s unlocked house capacity=%s at level=%s",
            profile.profile_id,
            target,
            profile.level.level,
        )
        if self._notification_bus is None:
            return
        try:
            await self._notification_bus.publish(
                LifecycleNotification(
                    kind="house_capacity_unlocked",
                    profile_id=profile.profile_id,
                    cat_name="",
                    breed="",
                    new_level=profile.level.level,
                    new_capacity=target,
                )
            )
        except Exception:  # noqa: BLE001
            logger.warning(
                "leveling: failed to publish capacity-unlock notification profile_id=%s",
                profile.profile_id,
                exc_info=True,
            )

    async def _read_house(self, house_id: uuid.UUID) -> House | None:
        """Load a house from hot state, falling back to cold storage."""
        assert self._houses is not None and self._house_hot_state is not None
        try:
            house = await self._house_hot_state.get(house_id)
        except Exception:  # noqa: BLE001
            house = None
        if house is not None:
            return house
        try:
            return await self._houses.get_by_id(house_id)
        except ValueError:
            return None
