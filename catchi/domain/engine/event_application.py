from __future__ import annotations

from catchi.domain.admin import build_patch_update
from catchi.domain.behavior.applier import apply_reaction
from catchi.domain.cat import Cat
from catchi.domain.events import (
    AdminCatPatched,
    AdminSilentReadopted,
    AdoptedCat,
    CatDied,
    DomainEvent,
    CatRenamed,
    InteractionOccurred,
    LifeStageAdvanced,
    WentToSleep,
    WokeUp,
)
from catchi.domain.interactions import InteractionRecord
from catchi.domain.lifecycle import default_stage_multipliers


def apply_event(cat: Cat | None, event: DomainEvent) -> Cat | None:
    """Apply a durable cat event to the in-memory state.

    Used by both the read-side recovery path and the engine's stream consumer.
    Uses `event.at` for any timestamp stamping so replay is deterministic.
    """
    if isinstance(event, AdoptedCat):
        return event.cat
    if cat is None:
        return None
    if isinstance(event, InteractionOccurred):
        strength = default_stage_multipliers(cat.life_stage).reaction_strength
        new_needs = apply_reaction(cat.needs, event.reaction, strength=strength)
        record = InteractionRecord(
            interaction=event.interaction,
            reaction=event.reaction,
            at=event.at,
        )
        return cat.model_copy(
            update={
                "needs": new_needs,
                "interaction_history": [*cat.interaction_history, record],
                "last_tick_update": event.at,
            }
        )
    if isinstance(event, WentToSleep):
        return cat.go_to_sleep()
    if isinstance(event, WokeUp):
        return cat.wake_up()
    if isinstance(event, CatRenamed):
        return cat.with_new_name(event.new_name)
    if isinstance(event, LifeStageAdvanced):
        return cat.with_advanced_stage(event.new_stage)
    if isinstance(event, CatDied):
        return cat.die()
    if isinstance(event, AdminCatPatched):
        update = build_patch_update(cat, event.patch)
        if not update:
            return cat
        return cat.model_copy(update=update)
    if isinstance(event, AdminSilentReadopted):
        # New cat is appended as AdoptedCat right before this; replay relies on
        # that event for state, so AdminSilentReadopted is purely an audit fact.
        return cat
    return cat
