from __future__ import annotations

import random

from catchi.domain.behavior import tuning
from catchi.domain.behavior.context import InteractionContext
from catchi.domain.behavior.memory import MemoryTrace
from catchi.domain.behavior.policies.base import (
    _TraceData,
    bernoulli,
    fatigue,
    sample_intensity,
    sigmoid,
    weighted_choice,
)
from catchi.domain.behavior.state import EffectiveState
from catchi.domain.interactions import Pet
from catchi.domain.needs import Needs
from catchi.domain.personality import Personality
from catchi.domain.reactions import (
    CatBites,
    CatRefusedPetting,
    CatScratches,
    Petted,
    Reaction,
)


class PetPolicy:
    INTERACTION = Pet
    CANDIDATE_REACTIONS = (Petted, CatRefusedPetting, CatBites, CatScratches)

    def decide(
        self,
        state: EffectiveState,
        personality: Personality,
        needs: Needs,
        memory: MemoryTrace,
        interaction: Pet,
        rng: random.Random,
        context: InteractionContext,
    ) -> tuple[Reaction, _TraceData]:
        fatigue_term = fatigue(memory, "Pet")
        duration_bonus = sigmoid(
            interaction.duration_seconds / tuning.PET_DURATION_TOLERANCE_S - 1.0
        )
        channel_val = memory.per_channel_valence.get("Pet", 0.0)

        score = (
            state.tolerance
            - tuning.PET_FATIGUE_PENALTY * fatigue_term
            - tuning.PET_DURATION_DRAG * duration_bonus
            + tuning.PET_CHANNEL_VAL_WEIGHT * channel_val
        )
        p_accept = sigmoid(score * tuning.PET_P_ACCEPT_STEEPNESS)

        trace = _TraceData()
        trace.stage1_probabilities = {"accept": p_accept, "refuse": 1.0 - p_accept}
        trace.factors.extend(
            [
                ("tolerance", state.tolerance, "+accept"),
                ("fatigue", fatigue_term * tuning.PET_FATIGUE_PENALTY, "+refuse"),
                ("duration_drag", duration_bonus * tuning.PET_DURATION_DRAG, "+refuse"),
                (
                    "channel_valence",
                    channel_val * tuning.PET_CHANNEL_VAL_WEIGHT,
                    "+accept",
                ),
            ]
        )

        if bernoulli(rng, p_accept):
            intensity = sample_intensity(
                rng,
                mean=tuning.PET_BASE_HAPPINESS_MEAN
                + tuning.PET_BOND_HAPPINESS_WEIGHT * state.bond,
                sigma=tuning.PET_HAPPINESS_NOISE_SIGMA,
            )
            return Petted(happiness_increase=intensity), trace

        # Stage 2b: refuse — choose among passive / bite / scratch
        passive_w = max(0.1, 1.0 - personality.aggression)
        bite_w = personality.aggression * state.arousal * state.wariness
        scratch_w = personality.aggression * (1.0 - state.tolerance)
        total = passive_w + bite_w + scratch_w
        trace.stage2_probabilities = {
            "CatRefusedPetting": passive_w / total,
            "CatBites": bite_w / total,
            "CatScratches": scratch_w / total,
        }

        chosen_cls = weighted_choice(
            rng,
            [
                (CatRefusedPetting, passive_w),
                (CatBites, bite_w),
                (CatScratches, scratch_w),
            ],
        )

        happiness_drop = sample_intensity(
            rng,
            mean=tuning.PET_REFUSE_HAPPINESS_BASE
            + tuning.PET_REFUSE_WARINESS_WEIGHT * state.wariness
            + tuning.PET_REFUSE_INTOLERANCE_WEIGHT * (1.0 - state.tolerance),
            sigma=tuning.PET_HAPPINESS_NOISE_SIGMA,
        )
        return chosen_cls(happiness_decrease=happiness_drop), trace
