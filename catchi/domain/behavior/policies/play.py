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
from catchi.domain.interactions import Play
from catchi.domain.needs import Needs
from catchi.domain.personality import Personality
from catchi.domain.reactions import CatRefusedPlay, Played, Reaction


class PlayPolicy:
    INTERACTION = Play
    CANDIDATE_REACTIONS = (Played, CatRefusedPlay)

    def decide(
        self,
        state: EffectiveState,
        personality: Personality,
        needs: Needs,
        memory: MemoryTrace,
        interaction: Play,
        rng: random.Random,
        context: InteractionContext,
    ) -> tuple[Reaction, _TraceData]:
        fatigue_term = fatigue(memory, "Play")
        channel_val = memory.per_channel_valence.get("Play", 0.0)

        score = (
            tuning.PLAY_TOLERANCE_WEIGHT * state.tolerance
            + tuning.PLAY_AROUSAL_WEIGHT * state.arousal
            + tuning.PLAY_CHANNEL_VAL_WEIGHT * channel_val
            - tuning.PLAY_FATIGUE_PENALTY * fatigue_term
            - tuning.PLAY_BASELINE
        )
        p_accept = sigmoid(score * tuning.PLAY_P_ACCEPT_STEEPNESS)

        trace = _TraceData()
        trace.stage1_probabilities = {"accept": p_accept, "refuse": 1.0 - p_accept}
        trace.factors.extend(
            [
                (
                    "tolerance",
                    state.tolerance * tuning.PLAY_TOLERANCE_WEIGHT,
                    "+accept",
                ),
                ("arousal", state.arousal * tuning.PLAY_AROUSAL_WEIGHT, "+accept"),
                ("fatigue", fatigue_term * tuning.PLAY_FATIGUE_PENALTY, "+refuse"),
                (
                    "channel_valence",
                    channel_val * tuning.PLAY_CHANNEL_VAL_WEIGHT,
                    "+accept",
                ),
            ]
        )

        if bernoulli(rng, p_accept):
            happiness_increase = sample_intensity(
                rng,
                mean=tuning.PLAY_HAPPINESS_BASE_MEAN
                + tuning.PLAY_HAPPINESS_AROUSAL_WEIGHT * state.arousal,
                sigma=tuning.PLAY_HAPPINESS_NOISE_SIGMA,
            )
            return Played(happiness_increase=happiness_increase), trace

        happiness_decrease = sample_intensity(
            rng,
            mean=tuning.PLAY_REFUSE_HAPPINESS_MEAN,
            sigma=tuning.PLAY_REFUSE_HAPPINESS_NOISE_SIGMA,
        )
        return CatRefusedPlay(happiness_decrease=happiness_decrease), trace
