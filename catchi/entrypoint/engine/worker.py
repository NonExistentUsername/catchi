from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state import IHotStateCache
from catchi.adapters.hot_state.house_interface import IHouseHotStateCache
from catchi.adapters.notification_bus import INotificationBus, LifecycleNotification
from catchi.adapters.snapshot_store import ISnapshotStore
from catchi.domain.cat import Cat
from catchi.domain.engine import (
    AdminCatPatchApplier,
    AdminKillCatApplier,
    AdminSilentReadoptApplier,
    CatAdoptionApplier,
    CatRenameApplier,
    DeathSideEffects,
    HouseCreationApplier,
    InteractionApplier,
    ShopApplier,
    TickProcessor,
    apply_event,
    short_cat_id,
)
from catchi.domain.leveling import milestone_xp
from catchi.domain.services.profile_leveling_service import ProfileLevelingService
from catchi.domain.events import (
    AdminCatPatchRequested,
    AdminCatPatched,
    AdminKillCatRequested,
    AdminSilentReadoptRequested,
    AdminSilentReadopted,
    AdoptCatRequested,
    AdoptedCat,
    BuyItemQueued,
    CatAddedToHouse,
    CatDied,
    DomainEvent,
    HouseCapacityIncreased,
    CatRemovedFromHouse,
    CatRenamed,
    CatRenameRequested,
    HouseCreated,
    HouseCreationRequested,
    InteractionOccurred,
    InteractionQueued,
    LifeStageAdvanced,
    MoodChanged,
    ProfileLeveledUp,
    PurchasedItem,
    WentToSleep,
    WokeUp,
)

logger = logging.getLogger(__name__)


class ShardWorker:
    """Shard-scoped tick loop that consumes the stream, updates hot state,
    emits transition events, and snapshots periodically."""

    CONSUMER_GROUP = "engine"

    def __init__(
        self,
        *,
        shard_index: int,
        num_shards: int,
        tick_hz: int,
        snapshot_every_n_ticks: int,
        hot_state: IHotStateCache,
        event_log: IEventLog,
        snapshot_store: ISnapshotStore,
        tick_processor: TickProcessor,
        interaction_applier: InteractionApplier | None = None,
        adoption_applier: CatAdoptionApplier | None = None,
        rename_applier: CatRenameApplier | None = None,
        shop_applier: ShopApplier | None = None,
        admin_patch_applier: AdminCatPatchApplier | None = None,
        admin_kill_applier: AdminKillCatApplier | None = None,
        admin_silent_readopt_applier: AdminSilentReadoptApplier | None = None,
        house_creation_applier: HouseCreationApplier | None = None,
        death_side_effects: DeathSideEffects | None = None,
        notification_bus: INotificationBus | None = None,
        house_hot_state: IHouseHotStateCache | None = None,
        leveling_service: ProfileLevelingService | None = None,
        consumer_name: str | None = None,
    ):
        self._shard_index = shard_index
        self._num_shards = num_shards
        self._tick_hz = tick_hz
        self._tick_interval = 1.0 / tick_hz
        self._snapshot_every = snapshot_every_n_ticks
        self._hot_state = hot_state
        self._event_log = event_log
        self._snapshot_store = snapshot_store
        self._tick_processor = tick_processor
        self._interaction_applier = interaction_applier
        self._adoption_applier = adoption_applier
        self._rename_applier = rename_applier
        self._shop_applier = shop_applier
        self._admin_patch_applier = admin_patch_applier
        self._admin_kill_applier = admin_kill_applier
        self._admin_silent_readopt_applier = admin_silent_readopt_applier
        self._house_creation_applier = house_creation_applier
        self._death_side_effects = death_side_effects
        self._notification_bus = notification_bus
        self._house_hot_state = house_hot_state
        self._leveling_service = leveling_service
        self._consumer = consumer_name or f"worker-{shard_index}"

        self._owned: dict[uuid.UUID, Cat] = {}
        self._last_stream_id: dict[uuid.UUID, str] = {}
        self._last_snapshotted_id: dict[uuid.UUID, str] = {}
        self._stop = asyncio.Event()

        # Heartbeat counters — reset every heartbeat emit.
        self._events_consumed = 0
        self._events_emitted = 0
        self._snapshots_written = 0
        # Emit heartbeat roughly every 30 seconds of wall time.
        self._heartbeat_every = max(1, tick_hz * 30)

    def request_stop(self) -> None:
        logger.info("stop requested")
        self._stop.set()

    async def run(self) -> None:
        await self._bootstrap()
        await self._event_log.ensure_group(self._shard_index, self.CONSUMER_GROUP)
        logger.info(
            "engine start shard=%s/%s consumer=%s tick_hz=%s snapshot_every=%s owning=%s cats",
            self._shard_index,
            self._num_shards,
            self._consumer,
            self._tick_hz,
            self._snapshot_every,
            len(self._owned),
        )
        if self._interaction_applier is None:
            logger.warning(
                "no InteractionApplier configured — InteractionQueued events will be dropped"
            )

        tick_count = 0
        loop = asyncio.get_running_loop()
        while not self._stop.is_set():
            start = loop.time()

            await self._drain_pending_events()
            await self._tick_owned_cats()

            tick_count += 1
            if tick_count % self._snapshot_every == 0:
                await self.snapshot_all()
            if tick_count % self._heartbeat_every == 0:
                self._emit_heartbeat(tick_count)

            elapsed = loop.time() - start
            await asyncio.sleep(max(0.0, self._tick_interval - elapsed))

    async def run_once(self) -> None:
        """Single-tick helper used by tests to avoid the infinite loop."""
        await self._bootstrap()
        await self._event_log.ensure_group(self._shard_index, self.CONSUMER_GROUP)
        await self._drain_pending_events()
        await self._tick_owned_cats()

    async def _bootstrap(self) -> None:
        """Rehydrate owned cats from any existing Redis hot state on startup."""
        owned_ids = [
            cat_id
            async for cat_id in self._hot_state.iter_keys()
            if compute_shard(cat_id, self._num_shards) == self._shard_index
        ]
        loaded = await self._hot_state.get_many(owned_ids)
        for cat_id, cat in loaded.items():
            self._owned[cat_id] = cat
            logger.info("bootstrap loaded cat %s from hot state", short_cat_id(cat_id))

    async def _drain_pending_events(self) -> None:
        # block=0 in Redis means "block forever" — drain must be bounded so the
        # tick loop keeps advancing (snapshots, heartbeats, sleep/mood watchers).
        batch = await self._event_log.read_group(
            self._shard_index,
            self.CONSUMER_GROUP,
            self._consumer,
            count=256,
            block_ms=max(1, int(self._tick_interval * 1000)),
        )
        if batch:
            logger.debug("draining %s pending events", len(batch))
        for stream_id, event in batch:
            try:
                await self._apply_event(event, stream_id)
            except Exception:
                logger.warning(
                    "failed to apply event %s id=%s",
                    type(event).__name__,
                    stream_id,
                    exc_info=True,
                )
            finally:
                await self._event_log.ack(
                    self._shard_index, self.CONSUMER_GROUP, stream_id
                )
        self._events_consumed += len(batch)

    async def _apply_event(self, event: DomainEvent, stream_id: str) -> None:
        # House-scoped events are routed by event.house_id, not cat_id.
        if isinstance(event, HouseCreationRequested):
            if event.house_id is None:
                logger.warning(
                    "dropping HouseCreationRequested request=%s — missing house_id",
                    event.request_id,
                )
                return
            if compute_shard(event.house_id, self._num_shards) != self._shard_index:
                return
            if self._house_creation_applier is None:
                logger.warning(
                    "dropping HouseCreationRequested request=%s house=%s — no applier",
                    event.request_id,
                    event.house_id,
                )
                return
            logger.info(
                "consuming HouseCreationRequested house=%s profile_id=%s request=%s",
                event.house_id,
                event.profile_id,
                event.request_id,
            )
            await self._house_creation_applier.handle(event)
            return

        if isinstance(
            event,
            (
                HouseCreated,
                CatAddedToHouse,
                CatRemovedFromHouse,
                HouseCapacityIncreased,
            ),
        ):
            # Engine-produced facts — hot state was already updated inline. Just ack.
            return

        cat_id = event.cat_id
        # Shard routing: the producer shards by house_id when the event carries
        # one (see catchi/entrypoint/common/adoption.py), and by cat_id otherwise.
        # Mirror that here so the per-event shard filter doesn't silently drop
        # adoption requests routed via house_id.
        shard_key = event.house_id if event.house_id is not None else cat_id
        if compute_shard(shard_key, self._num_shards) != self._shard_index:
            logger.debug(
                "ignoring %s for cat %s — belongs to a different shard",
                type(event).__name__,
                short_cat_id(cat_id),
            )
            return

        # Engine-produced events — hot state was already updated inline when we emitted
        # them; re-applying here would double-count. Just advance the per-cat cursor.
        if isinstance(
            event,
            (
                InteractionOccurred,
                WentToSleep,
                WokeUp,
                MoodChanged,
                PurchasedItem,
                CatRenamed,
                LifeStageAdvanced,
                CatDied,
                ProfileLeveledUp,
                AdminCatPatched,
                AdminSilentReadopted,
            ),
        ):
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, AdoptCatRequested):
            if self._adoption_applier is None:
                logger.warning(
                    "dropping AdoptCatRequested request=%s cat=%s — no applier",
                    event.request_id,
                    short_cat_id(cat_id),
                )
                return
            logger.info(
                "consuming AdoptCatRequested cat=%s name=%s request=%s",
                short_cat_id(cat_id),
                event.name,
                event.request_id,
            )
            adopted = await self._adoption_applier.handle(event)
            if adopted is not None:
                self._owned[cat_id] = adopted
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, CatRenameRequested):
            if self._rename_applier is None:
                logger.warning(
                    "dropping CatRenameRequested request=%s cat=%s — no applier",
                    event.request_id,
                    short_cat_id(cat_id),
                )
                return
            logger.info(
                "consuming CatRenameRequested cat=%s new_name=%s request=%s",
                short_cat_id(cat_id),
                event.new_name,
                event.request_id,
            )
            renamed = await self._rename_applier.handle(event)
            if renamed is not None:
                self._owned[cat_id] = renamed
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, BuyItemQueued):
            if self._shop_applier is None:
                logger.warning(
                    "dropping BuyItemQueued request=%s cat=%s — no applier",
                    event.request_id,
                    short_cat_id(cat_id),
                )
                return
            logger.info(
                "consuming BuyItemQueued cat=%s food=%s request=%s",
                short_cat_id(cat_id),
                event.food_type.value,
                event.request_id,
            )
            await self._shop_applier.handle(event)
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, AdminCatPatchRequested):
            if self._admin_patch_applier is None:
                logger.warning(
                    "dropping AdminCatPatchRequested request=%s cat=%s — no applier",
                    event.request_id,
                    short_cat_id(cat_id),
                )
                return
            logger.info(
                "consuming AdminCatPatchRequested cat=%s actor=%s request=%s",
                short_cat_id(cat_id),
                event.actor_telegram_id,
                event.request_id,
            )
            patched = await self._admin_patch_applier.handle(event)
            if patched is not None:
                self._owned[cat_id] = patched
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, AdminKillCatRequested):
            if self._admin_kill_applier is None:
                logger.warning(
                    "dropping AdminKillCatRequested request=%s cat=%s — no applier",
                    event.request_id,
                    short_cat_id(cat_id),
                )
                return
            logger.info(
                "consuming AdminKillCatRequested cat=%s actor=%s silent=%s request=%s",
                short_cat_id(cat_id),
                event.actor_telegram_id,
                event.silent,
                event.request_id,
            )
            killed = await self._admin_kill_applier.handle(event)
            if killed is not None:
                self._owned[cat_id] = killed
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, AdminSilentReadoptRequested):
            if self._admin_silent_readopt_applier is None:
                logger.warning(
                    "dropping AdminSilentReadoptRequested request=%s target=%s — no applier",
                    event.request_id,
                    event.target_telegram_id,
                )
                return
            logger.info(
                "consuming AdminSilentReadoptRequested target=%s actor=%s request=%s",
                event.target_telegram_id,
                event.actor_telegram_id,
                event.request_id,
            )
            new_cat = await self._admin_silent_readopt_applier.handle(event)
            if new_cat is not None:
                self._owned[new_cat.cat_id] = new_cat
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, InteractionQueued):
            if self._interaction_applier is None:
                logger.warning(
                    "dropping InteractionQueued request=%s cat=%s — no applier",
                    event.request_id,
                    short_cat_id(cat_id),
                )
                return
            logger.info(
                "consuming InteractionQueued cat=%s interaction=%s request=%s",
                short_cat_id(cat_id),
                type(event.interaction).__name__,
                event.request_id,
            )
            updated = await self._interaction_applier.handle(event)
            if updated is not None:
                self._owned[cat_id] = updated
            self._last_stream_id[cat_id] = stream_id
            return

        if isinstance(event, AdoptedCat):
            cat = event.cat
            logger.info(
                "consuming AdoptedCat cat=%s name=%s breed=%s",
                short_cat_id(cat_id),
                event.cat.name,
                event.cat.breed.value,
            )
        else:
            cat = self._owned.get(cat_id)
            if cat is None:
                cat = await self._hot_state.get(cat_id)
            if cat is None:
                logger.debug(
                    "skipping %s for unknown cat %s",
                    type(event).__name__,
                    short_cat_id(cat_id),
                )
                return
            logger.info(
                "consuming %s cat=%s", type(event).__name__, short_cat_id(cat_id)
            )
            cat = apply_event(cat, event)

        if cat is None:
            return
        self._owned[cat_id] = cat
        self._last_stream_id[cat_id] = stream_id
        await self._hot_state.set(cat_id, cat)

    async def _tick_owned_cats(self) -> None:
        # Hot state is only refreshed when meaningful events emit. Read consumers
        # apply the passive updater on cache hits so idle reads still see fresh needs.
        now = datetime.now(tz=timezone.utc)
        for cat_id, cat in list(self._owned.items()):
            ticked, events = self._tick_processor.process(cat, now)
            self._owned[cat_id] = ticked
            if not events:
                continue
            await self._hot_state.set(cat_id, ticked)
            for emitted in events:
                stream_id = await self._event_log.append(self._shard_index, emitted)
                self._last_stream_id[cat_id] = stream_id
                self._events_emitted += 1
                logger.info(
                    "emit %s cat=%s stream_id=%s",
                    type(emitted).__name__,
                    short_cat_id(cat_id),
                    stream_id,
                )
                if isinstance(emitted, CatDied):
                    await self._handle_death(ticked, emitted)
                elif isinstance(emitted, LifeStageAdvanced):
                    await self._publish_stage_advance(ticked, emitted)
                    await self._award_stage_advance_xp(ticked, emitted)

    async def _resolve_owner_profile_id(self, cat: Cat) -> uuid.UUID | None:
        """Find the cat's owner via the House aggregate (`profile_id` denormalized on it)."""
        if cat.house_id is None or self._house_hot_state is None:
            return None
        try:
            house = await self._house_hot_state.get(cat.house_id)
        except Exception:  # noqa: BLE001
            logger.warning(
                "owner lookup failed for cat=%s house=%s",
                short_cat_id(cat.cat_id),
                cat.house_id,
                exc_info=True,
            )
            return None
        return house.profile_id if house is not None else None

    async def _publish_stage_advance(
        self, cat: Cat, event: LifeStageAdvanced
    ) -> None:
        if self._notification_bus is None:
            return
        profile_id = await self._resolve_owner_profile_id(cat)
        if profile_id is None:
            return
        notification = LifecycleNotification(
            kind="life_stage_advanced",
            profile_id=profile_id,
            cat_name=cat.name,
            breed=cat.breed.value,
            previous_stage=event.previous_stage.value,
            new_stage=event.new_stage.value,
        )
        try:
            await self._notification_bus.publish(notification)
        except Exception:  # noqa: BLE001
            logger.warning(
                "failed to publish stage-advance notification for cat=%s",
                short_cat_id(cat.cat_id),
                exc_info=True,
            )

    async def _award_stage_advance_xp(
        self, cat: Cat, event: LifeStageAdvanced
    ) -> None:
        """Grant the owner milestone XP when one of their cats advances a life stage."""
        if self._leveling_service is None:
            return
        profile_id = await self._resolve_owner_profile_id(cat)
        if profile_id is None:
            return
        await self._leveling_service.award_experience(
            profile_id=profile_id,
            amount=milestone_xp("life_stage_advanced"),
            cat_id=cat.cat_id,
            house_id=cat.house_id,
            at=event.at,
            cat_name=cat.name,
            breed=cat.breed.value,
        )

    async def _handle_death(self, cat: Cat, event: CatDied) -> None:
        """Apply the natural-death side effects (memorial, profile clear, notification).

        The dead cat stays in hot state (and in `self._owned`) so the frontend can
        render the death overlay; the next adoption will overwrite the entry. We
        also stop ticking it via the dead-guard in TickProcessor.
        """
        if self._death_side_effects is None:
            return
        await self._death_side_effects.apply(cat, event)

    async def snapshot_all(self) -> None:
        if not self._owned:
            return
        written = 0
        for cat_id, cat in self._owned.items():
            last_id = self._last_stream_id.get(cat_id, "0")
            # Only rewrite when the per-cat cursor advanced — idle cats keep
            # the same canonical state on disk and don't need a refresh.
            if self._last_snapshotted_id.get(cat_id) == last_id:
                continue
            await self._snapshot_store.save(cat, last_stream_id=last_id)
            self._last_snapshotted_id[cat_id] = last_id
            self._snapshots_written += 1
            written += 1
        for stale_id in list(self._last_snapshotted_id):
            if stale_id not in self._owned:
                self._last_snapshotted_id.pop(stale_id, None)
        if written:
            logger.info(
                "wrote %s snapshot(s) (%s skipped)",
                written,
                len(self._owned) - written,
            )

    def _emit_heartbeat(self, tick_count: int) -> None:
        logger.info(
            "heartbeat ticks=%s owning=%s consumed=%s emitted=%s snapshots=%s",
            tick_count,
            len(self._owned),
            self._events_consumed,
            self._events_emitted,
            self._snapshots_written,
        )
        self._events_consumed = 0
        self._events_emitted = 0
        self._snapshots_written = 0
