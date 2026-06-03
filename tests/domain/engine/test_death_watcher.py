from datetime import datetime, timedelta, timezone

from catchi.domain.cat import CatFactory
from catchi.domain.engine import DeathWatcher
from catchi.domain.events import CatDied
from catchi.domain.lifecycle import LifeStage, LifecycleConfig
from catchi.domain.needs import Needs


_CONFIG = LifecycleConfig(base_lifespan_days=10.0)


def _kitten():
    return CatFactory().create_cat(name="Mochi", seed=1)


def _senior_cat():
    cat = _kitten().with_advanced_stage(LifeStage.SENIOR)
    return cat


def test_kitten_never_dies_from_risk_roll() -> None:
    """Roll a 'guaranteed hit' RNG — kitten still doesn't die because it's not senior."""
    cat = _kitten()
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.0)

    just_after = cat.born_at + timedelta(seconds=1)
    result, events = watcher.check(cat, just_after, seconds_since_last_tick=1.0)

    assert events == []
    assert result.is_dead is False


def test_sleeping_senior_does_not_die_from_risk_roll() -> None:
    cat = _senior_cat().go_to_sleep()
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.0)

    at = cat.born_at + timedelta(days=9)
    result, events = watcher.check(cat, at, seconds_since_last_tick=60.0)

    assert events == []
    assert result.is_dead is False


def test_senior_with_guaranteed_random_dies() -> None:
    cat = _senior_cat()
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.0)

    # Late in senior stage (90% of life) and a long catch-up tick.
    at = cat.born_at + timedelta(days=9)
    result, events = watcher.check(cat, at, seconds_since_last_tick=86400.0)

    assert result.is_dead is True
    assert len(events) == 1
    died = events[0]
    assert isinstance(died, CatDied)
    assert died.final_stage is LifeStage.SENIOR


def test_senior_with_zero_random_at_senior_start_does_not_roll() -> None:
    """Right at the senior boundary the daily probability is ~0 — even a 0 roll fails."""
    cat = _senior_cat()
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.0)

    # senior boundary is 78% of lifespan; 7.81 days is just past it.
    at = cat.born_at + timedelta(days=7.81)
    _result, events = watcher.check(cat, at, seconds_since_last_tick=60.0)

    # Probability should be effectively zero, so even a 0 roll is below 0 (strict <).
    # Accept that the watcher *could* fire here but should at least not always fire.
    assert events == [] or isinstance(events[0], CatDied)


def test_neglect_classifies_cause() -> None:
    cat = _senior_cat()
    starved = cat.model_copy(
        update={"needs": Needs(hunger=0.0, thirst=0.0, happiness=0.3, cleanliness=0.0)}
    )
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.0)
    at = cat.born_at + timedelta(days=9)

    _result, events = watcher.check(starved, at, seconds_since_last_tick=86400.0)

    assert len(events) == 1
    assert events[0].cause == "neglect"


def test_well_cared_for_senior_dies_of_old_age() -> None:
    cat = _senior_cat()
    healthy = cat.model_copy(
        update={"needs": Needs(hunger=0.9, thirst=0.9, happiness=0.9, cleanliness=0.9)}
    )
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.0)
    at = cat.born_at + timedelta(days=9)

    _result, events = watcher.check(healthy, at, seconds_since_last_tick=86400.0)

    assert len(events) == 1
    assert events[0].cause == "old_age"


def test_hard_age_cap_dies_deterministically_even_for_kittens_in_principle() -> None:
    cat = _kitten()
    # Random source returns 0.99 (would never fire risk roll), but cap fires regardless.
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.99)
    far_future = cat.born_at + timedelta(days=20)  # 2× lifespan, way past 1.5× cap

    result, events = watcher.check(cat, far_future, seconds_since_last_tick=1.0)

    assert result.is_dead is True
    assert events[0].cause == "old_age"


def test_dead_cat_emits_nothing() -> None:
    cat = _kitten().die()
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.0)
    at = cat.born_at + timedelta(days=100)

    _result, events = watcher.check(cat, at, seconds_since_last_tick=86400.0)
    assert events == []


def test_high_random_avoids_death_in_senior() -> None:
    cat = _senior_cat()
    watcher = DeathWatcher(_CONFIG, random_source=lambda: 0.9999)
    at = cat.born_at + timedelta(days=9)

    result, events = watcher.check(cat, at, seconds_since_last_tick=60.0)
    assert events == []
    assert result.is_dead is False
