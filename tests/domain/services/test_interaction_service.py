from datetime import timedelta

import pytest

from catchi.domain.behavior import InteractionResolver
from catchi.domain.cat import CatFactory, PassiveCatUpdater
from catchi.domain.interactions import Pet
from catchi.domain.inventory import Inventory
from catchi.domain.needs import PassiveNeedsUpdater
from catchi.domain.services.interaction_service import InteractionService
from catchi.domain.wallet import Wallet


def _service() -> InteractionService:
    return InteractionService(
        resolver=InteractionResolver(),
        passive_updater=PassiveCatUpdater(PassiveNeedsUpdater()),
    )


def test_apply_interaction_decays_needs_before_applying_reaction() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    later = cat.last_tick_update + timedelta(seconds=100)
    starting_hunger = cat.needs.hunger

    result = _service().apply_interaction(
        cat=cat,
        interaction=Pet(duration_seconds=5.0),
        wallet=Wallet(),
        inventory=Inventory(),
        now=later,
    )

    assert result.cat.needs.hunger < starting_hunger


def test_apply_interaction_advances_last_tick_update_to_now() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    later = cat.last_tick_update + timedelta(seconds=100)

    result = _service().apply_interaction(
        cat=cat,
        interaction=Pet(duration_seconds=5.0),
        wallet=Wallet(),
        inventory=Inventory(),
        now=later,
    )

    assert result.cat.last_tick_update == later


def test_apply_interaction_refuses_when_cat_is_asleep() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1).go_to_sleep()
    later = cat.last_tick_update + timedelta(seconds=100)

    with pytest.raises(ValueError, match="cat_asleep"):
        _service().apply_interaction(
            cat=cat,
            interaction=Pet(duration_seconds=5.0),
            wallet=Wallet(),
            inventory=Inventory(),
            now=later,
        )
