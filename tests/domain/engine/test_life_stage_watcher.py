from datetime import datetime, timedelta, timezone

from catchi.domain.cat import CatFactory
from catchi.domain.engine import LifeStageWatcher
from catchi.domain.events import LifeStageAdvanced
from catchi.domain.lifecycle import LifeStage, LifecycleConfig


_CONFIG = LifecycleConfig(base_lifespan_days=10.0)


def _kitten() -> "Cat":  # type: ignore[name-defined]
    return CatFactory().create_cat(name="Mochi", seed=1)


def test_freshly_born_cat_stays_kitten() -> None:
    cat = _kitten()
    watcher = LifeStageWatcher(_CONFIG)

    result, events = watcher.check(cat, cat.born_at + timedelta(seconds=1))

    assert result.life_stage == LifeStage.KITTEN
    assert events == []


def test_aged_cat_advances_one_stage_at_a_time_if_only_one_threshold_crossed() -> None:
    cat = _kitten()
    watcher = LifeStageWatcher(_CONFIG)

    # ~20% of lifespan → adolescent (boundary 0.13–0.31)
    later = cat.born_at + timedelta(days=2)
    result, events = watcher.check(cat, later)

    assert result.life_stage == LifeStage.ADOLESCENT
    assert len(events) == 1
    advanced = events[0]
    assert isinstance(advanced, LifeStageAdvanced)
    assert advanced.previous_stage == LifeStage.KITTEN
    assert advanced.new_stage == LifeStage.ADOLESCENT


def test_aged_cat_skips_to_senior_if_many_stages_crossed_in_one_tick() -> None:
    """A long catch-up tick (e.g. after engine downtime) jumps directly to current age."""
    cat = _kitten()
    watcher = LifeStageWatcher(_CONFIG)

    far_future = cat.born_at + timedelta(days=9)  # deep in senior territory
    result, events = watcher.check(cat, far_future)

    assert result.life_stage == LifeStage.SENIOR
    assert len(events) == 1
    assert events[0].new_stage == LifeStage.SENIOR
    assert events[0].previous_stage == LifeStage.KITTEN


def test_already_at_correct_stage_emits_nothing() -> None:
    cat = _kitten().with_advanced_stage(LifeStage.ADULT)
    watcher = LifeStageWatcher(_CONFIG)

    # 35% of lifespan → adult range
    at = cat.born_at + timedelta(days=4)
    result, events = watcher.check(cat, at)

    assert result.life_stage == LifeStage.ADULT
    assert events == []


def test_dead_cat_never_advances() -> None:
    cat = _kitten().die()
    watcher = LifeStageWatcher(_CONFIG)

    far_future = cat.born_at + timedelta(days=100)
    result, events = watcher.check(cat, far_future)

    assert result.life_stage == LifeStage.KITTEN  # frozen at death
    assert events == []


def test_repeated_check_in_same_state_is_idempotent() -> None:
    cat = _kitten()
    watcher = LifeStageWatcher(_CONFIG)

    later = cat.born_at + timedelta(days=2)
    cat, events_first = watcher.check(cat, later)
    cat, events_second = watcher.check(cat, later)

    assert len(events_first) == 1
    assert events_second == []
