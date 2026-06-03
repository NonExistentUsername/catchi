from datetime import timedelta

from catchi.domain.cat import CatFactory, PassiveCatUpdater
from catchi.domain.needs import PassiveNeedsUpdater


def test_update_cat_advances_last_tick_to_caller_provided_now() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    now = cat.last_tick_update + timedelta(seconds=30)
    updater = PassiveCatUpdater(PassiveNeedsUpdater())

    updated = updater.update_cat(cat, now)

    assert updated.last_tick_update == now


def test_update_cat_is_deterministic_across_calls() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    now = cat.last_tick_update + timedelta(seconds=30)
    updater = PassiveCatUpdater(PassiveNeedsUpdater())

    first = updater.update_cat(cat, now)
    second = updater.update_cat(cat, now)

    assert first == second
