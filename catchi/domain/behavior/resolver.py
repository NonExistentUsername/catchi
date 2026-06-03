from __future__ import annotations

import random
from datetime import datetime, timezone

from catchi.domain.behavior.context import InteractionContext
from catchi.domain.behavior.memory import MemoryTrace
from catchi.domain.behavior.policies import POLICIES
from catchi.domain.behavior.state import EffectiveState
from catchi.domain.behavior.trace import DecisionTrace
from catchi.domain.cat import Cat
from catchi.domain.interactions import Interaction
from catchi.domain.reactions import Reaction


class InteractionResolver:
    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()

    def resolve(
        self,
        cat: Cat,
        interaction: Interaction,
        context: InteractionContext | None = None,
        *,
        seed: int | None = None,
        explain: bool = False,
    ) -> Reaction | tuple[Reaction, DecisionTrace]:
        rng = random.Random(seed) if seed is not None else self._rng
        now = datetime.now(tz=timezone.utc)

        memory = MemoryTrace.from_history(cat.interaction_history, now)
        state = EffectiveState.derive(cat.personality, cat.needs, memory)
        policy = POLICIES[type(interaction)]
        ctx = context if context is not None else InteractionContext()

        reaction, trace_data = policy.decide(
            state, cat.personality, cat.needs, memory, interaction, rng, ctx
        )

        if explain:
            trace = DecisionTrace.build(state, cat.personality, trace_data, reaction)
            return reaction, trace

        return reaction
