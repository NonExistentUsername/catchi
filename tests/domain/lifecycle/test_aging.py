from datetime import datetime, timedelta, timezone

from catchi.domain.breed import BreedType
from catchi.domain.lifecycle import (
    LifecycleConfig,
    LifeStage,
    compute_age_seconds,
    compute_life_fraction,
    compute_lifespan_seconds,
    compute_stage,
)

_BORN = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
_CONFIG = LifecycleConfig(base_lifespan_days=10.0)  # short for clean math


def test_age_seconds_is_zero_at_birth() -> None:
    assert compute_age_seconds(_BORN, _BORN) == 0.0


def test_age_seconds_advances_with_real_time() -> None:
    later = _BORN + timedelta(seconds=42)
    assert compute_age_seconds(_BORN, later) == 42.0


def test_age_seconds_clamps_to_zero_for_negative_delta() -> None:
    # Defensive: clock-skew shouldn't produce negative ages.
    earlier = _BORN - timedelta(seconds=10)
    assert compute_age_seconds(_BORN, earlier) == 0.0


def test_lifespan_uses_breed_multiplier() -> None:
    persian = compute_lifespan_seconds(BreedType.PERSIAN, _CONFIG)
    lykoi = compute_lifespan_seconds(BreedType.LYKOI, _CONFIG)
    base = 10.0 * 86400.0
    assert persian == base * 1.20
    assert lykoi == base * 0.80


def test_life_fraction_can_exceed_one_for_overdue_cats() -> None:
    way_later = _BORN + timedelta(days=20)  # 2× lifespan
    frac = compute_life_fraction(_BORN, BreedType.TURKISH_VAN, way_later, _CONFIG)
    assert frac > 1.5


def test_compute_stage_at_birth_is_kitten() -> None:
    stage = compute_stage(_BORN, BreedType.TURKISH_VAN, _BORN, _CONFIG)
    assert stage == LifeStage.KITTEN


def test_compute_stage_progresses_through_all_stages() -> None:
    # Turkish Van has multiplier 1.0 → 10 days lifespan with this config.
    seen: list[LifeStage] = []
    for hours in range(0, 240 + 24, 24):  # 0d, 1d, ..., 10d
        at = _BORN + timedelta(hours=hours)
        seen.append(compute_stage(_BORN, BreedType.TURKISH_VAN, at, _CONFIG))
    # We must observe each stage in order, no regressions.
    expected_order = [
        LifeStage.KITTEN,
        LifeStage.ADOLESCENT,
        LifeStage.ADULT,
        LifeStage.MATURE,
        LifeStage.SENIOR,
    ]
    indices = [expected_order.index(s) for s in seen]
    assert indices == sorted(indices)
    assert set(seen) == set(expected_order)


def test_compute_stage_clamps_to_senior_past_lifespan() -> None:
    way_past = _BORN + timedelta(days=100)
    assert (
        compute_stage(_BORN, BreedType.TURKISH_VAN, way_past, _CONFIG)
        == LifeStage.SENIOR
    )


def test_short_lived_breed_reaches_senior_sooner() -> None:
    at = _BORN + timedelta(days=8)  # 80% of base lifespan
    long_breed = compute_stage(_BORN, BreedType.PERSIAN, at, _CONFIG)
    short_breed = compute_stage(_BORN, BreedType.LYKOI, at, _CONFIG)
    # Persian (1.20×) at 8/12 = 67% — Mature; Lykoi (0.80×) at 8/8 = 100% — Senior.
    assert short_breed == LifeStage.SENIOR
    assert long_breed != LifeStage.SENIOR
