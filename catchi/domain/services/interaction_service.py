from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from catchi.domain.behavior import DecisionTrace, InteractionContext, InteractionResolver
from catchi.domain.behavior.applier import apply_reaction
from catchi.domain.cat import Cat, PassiveCatUpdater
from catchi.domain.interactions import Feed, Interaction, InteractionRecord
from catchi.domain.inventory import Inventory
from catchi.domain.lifecycle import default_stage_multipliers
from catchi.domain.reactions import Fed, Reaction
from catchi.domain.rewards import get_success_interaction_reward, is_success_reaction
from catchi.domain.wallet import Wallet


@dataclass(frozen=True)
class InteractionResult:
    cat: Cat
    wallet: Wallet
    inventory: Inventory
    reaction: Reaction
    trace: DecisionTrace


class InteractionService:
    def __init__(
        self,
        resolver: InteractionResolver,
        passive_updater: PassiveCatUpdater,
    ):
        self._resolver = resolver
        self._passive_updater = passive_updater

    def apply_interaction(
        self,
        cat: Cat,
        interaction: Interaction,
        wallet: Wallet,
        inventory: Inventory,
        now: datetime,
    ) -> InteractionResult:
        if cat.is_dead:
            raise ValueError("cat_dead")
        if cat.is_asleep:
            raise ValueError("cat_asleep")

        # Bring the cat's needs forward to `now` before resolving the reaction —
        # otherwise the cat reads from the last hot-state snapshot, which only
        # advances on tick transitions, and the reaction would land on stale needs.
        cat = self._passive_updater.update_cat(cat, now)

        context = self._build_context(interaction, inventory)
        reaction, trace = self._resolver.resolve(
            cat, interaction, context, explain=True
        )

        strength = default_stage_multipliers(cat.life_stage).reaction_strength
        new_needs = apply_reaction(cat.needs, reaction, strength=strength)
        record = InteractionRecord(
            interaction=interaction, reaction=reaction, at=now
        )
        new_cat = cat.with_new_needs(new_needs, last_tick_update=now).with_new_record(
            record
        )

        new_wallet = wallet
        new_inventory = inventory
        if is_success_reaction(reaction):
            reward = get_success_interaction_reward(interaction)
            new_wallet = wallet.add(reward) if reward > 0 else wallet
            if isinstance(reaction, Fed) and context.food is not None:
                new_inventory = inventory.remove_item(context.food)

        return InteractionResult(
            cat=new_cat,
            wallet=new_wallet,
            inventory=new_inventory,
            reaction=reaction,
            trace=trace,
        )

    def _build_context(
        self, interaction: Interaction, inventory: Inventory
    ) -> InteractionContext:
        if isinstance(interaction, Feed):
            return InteractionContext(food=inventory.find_item(interaction.food_id))
        return InteractionContext()
