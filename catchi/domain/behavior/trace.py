from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.behavior.policies.base import _TraceData
from catchi.domain.behavior.state import EffectiveState, Mood
from catchi.domain.personality import Personality
from catchi.domain.reactions import Reaction


class FactorContribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    value: float
    direction: str


class DecisionTrace(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: EffectiveState
    mood: Mood
    stage1_probabilities: dict[str, float] = Field(default_factory=dict)
    stage2_probabilities: dict[str, float] = Field(default_factory=dict)
    top_factors: list[FactorContribution] = Field(default_factory=list)
    chosen_reaction: str

    def __str__(self) -> str:
        factors_str = "\n".join(
            f"  - {f.name}: {f.value:.3f} ({f.direction})" for f in self.top_factors
        )
        stage1_probs_str = ", ".join(
            f"{k}: {v:.2%}" for k, v in self.stage1_probabilities.items()
        )
        stage2_probs_str = ", ".join(
            f"{k}: {v:.2%}" for k, v in self.stage2_probabilities.items()
        )
        return (
            f"State: {self.state}\n"
            f"Mood: {self.mood}\n"
            f"Stage 1 Probabilities: {stage1_probs_str}\n"
            f"Stage 2 Probabilities: {stage2_probs_str}\n"
            f"Top Factors:\n{factors_str}\n"
            f"Chosen Reaction: {self.chosen_reaction}"
        )

    @classmethod
    def build(
        cls,
        state: EffectiveState,
        personality: Personality,
        data: _TraceData,
        reaction: Reaction,
        *,
        top_n: int = 5,
    ) -> "DecisionTrace":
        factors = [
            FactorContribution(name=n, value=v, direction=d)
            for n, v, d in sorted(data.factors, key=lambda t: abs(t[1]), reverse=True)[
                :top_n
            ]
        ]
        return cls(
            state=state,
            mood=Mood.classify(state, personality),
            stage1_probabilities=data.stage1_probabilities,
            stage2_probabilities=data.stage2_probabilities,
            top_factors=factors,
            chosen_reaction=type(reaction).__name__,
        )
