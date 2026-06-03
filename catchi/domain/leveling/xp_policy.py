from __future__ import annotations

from typing import Literal

from catchi.domain.interactions import Interaction
from catchi.domain.rewards import get_success_interaction_reward

MilestoneKind = Literal["cat_adopted", "life_stage_advanced"]

_MILESTONE_XP: dict[str, int] = {
    "cat_adopted": 25,
    "life_stage_advanced": 15,
}


def interaction_xp(interaction: Interaction) -> int:
    """XP granted for a *successful* interaction.

    Mirrors the coin reward table (`get_success_interaction_reward`) so the
    interactions worth more coins are also worth more progression.
    """
    return get_success_interaction_reward(interaction)


def milestone_xp(kind: MilestoneKind) -> int:
    """XP granted for a lifecycle milestone (adopting a cat, advancing a stage)."""
    try:
        return _MILESTONE_XP[kind]
    except KeyError:
        raise ValueError(f"Unknown milestone kind: {kind}") from None
