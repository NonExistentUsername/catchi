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
from catchi.domain.interactions import Feed
from catchi.domain.needs import Needs, food_type_to_hunger_increase
from catchi.domain.personality import Personality
from catchi.domain.reactions import CatRefusedFood, Fed, Reaction


class FeedPolicy:
    INTERACTION = Feed
    CANDIDATE_REACTIONS = (Fed, CatRefusedFood)

    def decide(
        self,
        state: EffectiveState,
        personality: Personality,
        needs: Needs,
        memory: MemoryTrace,
        interaction: Feed,
        rng: random.Random,
        context: InteractionContext,
    ) -> tuple[Reaction, _TraceData]:
        if context.food is None:
            raise ValueError("FeedPolicy requires context.food")

        base_amount = food_type_to_hunger_increase(context.food.food_type)

        urgency = 1.0 - needs.hunger
        score = (
            tuning.FEED_TOLERANCE_WEIGHT * state.tolerance
            + tuning.FEED_HUNGER_WEIGHT * urgency
            - tuning.FEED_BASELINE
        )
        p_accept = sigmoid(score * tuning.FEED_P_ACCEPT_STEEPNESS)

        trace = _TraceData()
        trace.stage1_probabilities = {"accept": p_accept, "refuse": 1.0 - p_accept}
        trace.factors.extend(
            [
                (
                    "tolerance",
                    state.tolerance * tuning.FEED_TOLERANCE_WEIGHT,
                    "+accept",
                ),
                ("hunger_urgency", urgency * tuning.FEED_HUNGER_WEIGHT, "+accept"),
            ]
        )

        if bernoulli(rng, p_accept):
            amount = sample_intensity(
                rng,
                mean=base_amount * urgency,
                sigma=tuning.FEED_AMOUNT_NOISE_SIGMA,
                lo=tuning.FEED_AMOUNT_MIN,
                hi=1.0,
            )
            return Fed(amount=amount), trace

        return CatRefusedFood(), trace
