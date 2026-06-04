from datetime import timedelta

from catchi.domain.cat import CatFactory
from catchi.domain.leveling import ProfileLevel, total_xp_for_level
from catchi.domain.lifecycle import LifeStage
from catchi.domain.needs import Needs
from catchi.entrypoint.webapp.serializers import cat_to_view, next_unlock_to_view


def _cat(*, sleepiness: float, is_asleep: bool):
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    return cat.model_copy(
        update={
            "needs": Needs(**{**cat.needs.model_dump(), "sleepiness": sleepiness}),
            "is_asleep": is_asleep,
        }
    )


def test_cat_to_view_exposes_sleepiness_and_is_asleep() -> None:
    cat = _cat(sleepiness=0.42, is_asleep=False)

    view = cat_to_view(cat)

    assert view.is_asleep is False
    assert view.needs.sleepiness == 0.42


def test_cat_to_view_swaps_to_sleep_sprite_when_asleep() -> None:
    awake = _cat(sleepiness=0.1, is_asleep=False)
    asleep = _cat(sleepiness=0.7, is_asleep=True)

    awake_view = cat_to_view(awake)
    asleep_view = cat_to_view(asleep)

    assert awake_view.sprite_url != asleep_view.sprite_url
    assert "sleep" in asleep_view.sprite_url.lower()
    assert asleep_view.is_asleep is True


def test_cat_to_view_includes_lifecycle_fields() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    view = cat_to_view(cat)

    assert view.is_dead is False
    assert view.life_stage == LifeStage.KITTEN.value
    assert view.age_seconds >= 0.0
    assert view.lifespan_seconds > 0.0


def test_cat_to_view_reports_life_stage_after_advance() -> None:
    cat = (
        CatFactory()
        .create_cat(name="Mochi", seed=1)
        .with_advanced_stage(LifeStage.SENIOR)
    )
    view = cat_to_view(cat)
    assert view.life_stage == LifeStage.SENIOR.value


def test_cat_to_view_reports_dead_state() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1).die()
    view = cat_to_view(cat)
    assert view.is_dead is True


def test_next_unlock_to_view_points_to_following_threshold() -> None:
    view = next_unlock_to_view(ProfileLevel(total_xp=0))
    assert view is not None
    assert view.level == 5
    assert view.capacity == 2


def test_next_unlock_to_view_none_when_fully_unlocked() -> None:
    assert next_unlock_to_view(ProfileLevel(total_xp=total_xp_for_level(10))) is None


def test_cat_to_view_age_increases_with_old_birth() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    aged = cat.model_copy(update={"born_at": cat.born_at - timedelta(days=3)})
    fresh_view = cat_to_view(cat)
    aged_view = cat_to_view(aged)
    assert aged_view.age_seconds > fresh_view.age_seconds + 86_000
