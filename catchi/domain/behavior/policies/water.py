from __future__ import annotations

import random

from catchi.domain.behavior import tuning
from catchi.domain.behavior.context import InteractionContext
from catchi.domain.behavior.memory import MemoryTrace
from catchi.domain.behavior.policies.base import (
    _TraceData,
    bernoulli,
    sample_intensity,
    sigmoid,
)
from catchi.domain.behavior.state import EffectiveState
from catchi.domain.interactions import GiveWater
from catchi.domain.needs import Needs
from catchi.domain.personality import Personality
from catchi.domain.reactions import CatRefusedWater, GotWater, Reaction


class WaterPolicy:
    INTERACTION = GiveWater
    CANDIDATE_REACTIONS = (GotWater, CatRefusedWater)

    def decide(
        self,
        state: EffectiveState,
        personality: Personality,
        needs: Needs,
        memory: MemoryTrace,
        interaction: GiveWater,
        rng: random.Random,
        context: InteractionContext,
    ) -> tuple[Reaction, _TraceData]:
        urgency = 1.0 - needs.thirst
        score = (
            tuning.WATER_TOLERANCE_WEIGHT * state.tolerance
            + tuning.WATER_THIRST_WEIGHT * urgency
            - tuning.WATER_BASELINE
        )
        p_accept = sigmoid(score * tuning.WATER_P_ACCEPT_STEEPNESS)

        trace = _TraceData()
        trace.stage1_probabilities = {"accept": p_accept, "refuse": 1.0 - p_accept}
        trace.factors.extend(
            [
                (
                    "tolerance",
                    state.tolerance * tuning.WATER_TOLERANCE_WEIGHT,
                    "+accept",
                ),
                ("thirst_urgency", urgency * tuning.WATER_THIRST_WEIGHT, "+accept"),
            ]
        )

        if bernoulli(rng, p_accept):
            amount = sample_intensity(
                rng,
                mean=interaction.amount * urgency,
                sigma=tuning.WATER_AMOUNT_NOISE_SIGMA,
                lo=tuning.WATER_AMOUNT_MIN,
                hi=1.0,
            )
            return GotWater(amount=amount), trace

        return CatRefusedWater(), trace
