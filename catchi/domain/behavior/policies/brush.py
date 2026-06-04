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
)
from catchi.domain.behavior.state import EffectiveState
from catchi.domain.interactions import Brush
from catchi.domain.needs import Needs
from catchi.domain.personality import Personality
from catchi.domain.reactions import Brushed, CatRefusedBrushing, Reaction


class BrushPolicy:
    INTERACTION = Brush
    CANDIDATE_REACTIONS = (Brushed, CatRefusedBrushing)

    def decide(
        self,
        state: EffectiveState,
        personality: Personality,
        needs: Needs,
        memory: MemoryTrace,
        interaction: Brush,
        rng: random.Random,
        context: InteractionContext,
    ) -> tuple[Reaction, _TraceData]:
        fatigue_term = fatigue(memory, "Brush")
        channel_val = memory.per_channel_valence.get("Brush", 0.0)
        dirtiness = 1.0 - needs.cleanliness

        score = (
            tuning.BRUSH_TOLERANCE_WEIGHT * state.tolerance
            + tuning.BRUSH_DIRTY_WEIGHT * dirtiness
            + tuning.BRUSH_GROOMING_WEIGHT * personality.grooming
            + tuning.BRUSH_CHANNEL_VAL_WEIGHT * channel_val
            - tuning.BRUSH_FATIGUE_PENALTY * fatigue_term
            - tuning.BRUSH_BASELINE
        )
        p_accept = sigmoid(score * tuning.BRUSH_P_ACCEPT_STEEPNESS)

        trace = _TraceData()
        trace.stage1_probabilities = {"accept": p_accept, "refuse": 1.0 - p_accept}
        trace.factors.extend(
            [
                (
                    "tolerance",
                    state.tolerance * tuning.BRUSH_TOLERANCE_WEIGHT,
                    "+accept",
                ),
                ("dirtiness", dirtiness * tuning.BRUSH_DIRTY_WEIGHT, "+accept"),
                (
                    "grooming_trait",
                    personality.grooming * tuning.BRUSH_GROOMING_WEIGHT,
                    "+accept",
                ),
                (
                    "channel_valence",
                    channel_val * tuning.BRUSH_CHANNEL_VAL_WEIGHT,
                    "+accept",
                ),
                ("fatigue", fatigue_term * tuning.BRUSH_FATIGUE_PENALTY, "+refuse"),
            ]
        )

        if bernoulli(rng, p_accept):
            clean_gain = sample_intensity(
                rng,
                mean=tuning.BRUSH_CLEAN_GAIN_BASE
                + tuning.BRUSH_CLEAN_GAIN_DIRTY_WEIGHT * dirtiness,
                sigma=tuning.BRUSH_NOISE_SIGMA,
            )
            happiness_gain = sample_intensity(
                rng,
                mean=tuning.BRUSH_HAPPINESS_BASE
                + tuning.BRUSH_HAPPINESS_BOND_WEIGHT * state.bond,
                sigma=tuning.BRUSH_NOISE_SIGMA,
            )
            return (
                Brushed(
                    cleanliness_increase=clean_gain,
                    happiness_increase=happiness_gain,
                ),
                trace,
            )

        clean_drop = sample_intensity(
            rng,
            mean=tuning.BRUSH_REFUSE_CLEAN_DROP_MEAN,
            sigma=tuning.BRUSH_REFUSE_NOISE_SIGMA,
        )
        happiness_drop = sample_intensity(
            rng,
            mean=tuning.BRUSH_REFUSE_HAPPINESS_MEAN,
            sigma=tuning.BRUSH_REFUSE_NOISE_SIGMA,
        )
        return (
            CatRefusedBrushing(
                cleanliness_decrease=clean_drop,
                happiness_decrease=happiness_drop,
            ),
            trace,
        )
