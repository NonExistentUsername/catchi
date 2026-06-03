from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.behavior import tuning
from catchi.domain.behavior.memory import MemoryTrace
from catchi.domain.needs import Needs
from catchi.domain.personality import Personality


def _clip01(x: float) -> float:
    return max(0.0, min(1.0, x))


class EffectiveState(BaseModel):
    model_config = ConfigDict(frozen=True)

    tolerance: float = Field(ge=0.0, le=1.0)
    arousal: float = Field(ge=0.0, le=1.0)
    bond: float = Field(ge=0.0, le=1.0)
    wariness: float = Field(ge=0.0, le=1.0)

    @classmethod
    def derive(
        cls,
        personality: Personality,
        needs: Needs,
        memory: MemoryTrace,
    ) -> "EffectiveState":
        tolerance = _clip01(
            tuning.TOLERANCE_BASE
            + tuning.TOLERANCE_FROM_SOCIABILITY * personality.human_sociability
            - tuning.TOLERANCE_FROM_FEARFULNESS * personality.fearfulness
            + tuning.TOLERANCE_FROM_HAPPINESS * needs.happiness
            - tuning.TOLERANCE_FROM_WARINESS * memory.wariness
        )
        arousal = _clip01(
            tuning.AROUSAL_BASE
            + tuning.AROUSAL_FROM_HUNGER * (1.0 - needs.hunger)
            + tuning.AROUSAL_FROM_LOW_HAPPINESS * (1.0 - needs.happiness)
            + tuning.AROUSAL_FROM_PLAYFULNESS * personality.playfulness
            + tuning.AROUSAL_FROM_FEARFULNESS * personality.fearfulness
        )
        return cls(
            tolerance=tolerance,
            arousal=arousal,
            bond=memory.bond,
            wariness=memory.wariness,
        )


class Mood(str, Enum):
    CONTENT = "content"
    NEEDY = "needy"
    GRUMPY = "grumpy"
    SCARED = "scared"
    AGGRESSIVE = "aggressive"
    CALM = "calm"

    @staticmethod
    def classify(state: EffectiveState, personality: Personality) -> "Mood":
        if (
            state.wariness > tuning.MOOD_AGGRESSIVE_WARINESS_THRESHOLD
            and personality.aggression > tuning.MOOD_AGGRESSIVE_AGGRESSION_THRESHOLD
        ):
            return Mood.AGGRESSIVE
        if (
            state.tolerance < tuning.MOOD_SCARED_TOLERANCE_MAX
            and state.arousal > tuning.MOOD_SCARED_AROUSAL_MIN
        ):
            return Mood.SCARED
        if state.tolerance < tuning.MOOD_GRUMPY_TOLERANCE_MAX:
            return Mood.GRUMPY
        if (
            state.tolerance > tuning.MOOD_NEEDY_TOLERANCE_MIN
            and state.arousal > tuning.MOOD_NEEDY_AROUSAL_MIN
        ):
            return Mood.NEEDY
        if (
            state.tolerance > tuning.MOOD_CONTENT_TOLERANCE_MIN
            and state.wariness < tuning.MOOD_CONTENT_WARINESS_MAX
        ):
            return Mood.CONTENT
        return Mood.CALM
