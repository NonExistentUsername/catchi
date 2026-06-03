from __future__ import annotations

from datetime import datetime

from catchi.domain.behavior import EffectiveState, Mood
from catchi.domain.behavior.memory import MemoryTrace
from catchi.domain.cat import Cat
from catchi.domain.events import DomainEvent, MoodChanged


class MoodWatcher:
    """Emits MoodChanged when the derived mood crosses a classification threshold."""

    def check(
        self, pre: Cat, post: Cat, now: datetime
    ) -> tuple[Cat, list[DomainEvent]]:
        pre_mood = _mood(pre, now)
        post_mood = _mood(post, now)
        if pre_mood == post_mood:
            return post, []
        return post, [
            MoodChanged(
                cat_id=post.cat_id,
                at=now,
                previous_mood=pre_mood,
                new_mood=post_mood,
            )
        ]


def _mood(cat: Cat, now: datetime) -> Mood:
    memory = MemoryTrace.from_history(cat.interaction_history, now)
    state = EffectiveState.derive(cat.personality, cat.needs, memory)
    return Mood.classify(state, cat.personality)
