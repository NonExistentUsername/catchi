import uuid

import pytest

from catchi.domain.interactions import Brush, Feed, GiveWater, Pet, Play
from catchi.domain.leveling import interaction_xp, milestone_xp
from catchi.domain.rewards import get_success_interaction_reward


def test_interaction_xp_mirrors_coin_rewards() -> None:
    interactions = [
        Pet(duration_seconds=1.0),
        Play(duration_seconds=1.0),
        Brush(duration_seconds=1.0),
        GiveWater(amount=0.5),
        Feed(food_id=uuid.uuid4()),
    ]
    for interaction in interactions:
        assert interaction_xp(interaction) == get_success_interaction_reward(
            interaction
        )


def test_milestone_xp_known_kinds() -> None:
    assert milestone_xp("cat_adopted") > 0
    assert milestone_xp("life_stage_advanced") > 0


def test_milestone_xp_unknown_kind_rejected() -> None:
    with pytest.raises(ValueError):
        milestone_xp("nope")  # type: ignore[arg-type]
