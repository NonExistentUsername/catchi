import html as _html

from catchi.domain.behavior.state import Mood
from catchi.domain.reactions import (
    Brushed,
    CatBites,
    CatRefusedBrushing,
    CatRefusedFood,
    CatRefusedPetting,
    CatRefusedPlay,
    CatRefusedWater,
    CatScratches,
    Fed,
    GotWater,
    Petted,
    Played,
    Reaction,
)


MOOD_BADGES: dict[Mood, str] = {
    Mood.CONTENT: "😊",
    Mood.NEEDY: "🙀",
    Mood.GRUMPY: "😾",
    Mood.SCARED: "🙈",
    Mood.AGGRESSIVE: "😡",
    Mood.CALM: "😺",
}

_REACTION_LINES: dict[type[Reaction], str] = {
    Petted: "{name} leans into your hand and purrs.",
    CatRefusedPetting: "{name} pulls away, ears flat.",
    CatBites: "{name} bites your hand!",
    CatScratches: "{name} swipes a claw across your wrist.",
    Fed: "{name} crunches through the food.",
    CatRefusedFood: "{name} sniffs the bowl and walks off.",
    GotWater: "{name} laps up the water.",
    CatRefusedWater: "{name} ignores the water.",
    Played: "{name} pounces after the toy.",
    CatRefusedPlay: "{name} stares at the toy, unimpressed.",
    Brushed: "{name} closes their eyes while you brush.",
    CatRefusedBrushing: "{name} squirms out of reach.",
}


def _format_deltas(reaction: Reaction) -> str:
    parts: list[str] = []
    match reaction:
        case Fed(amount=a):
            parts.append(f"+{a:.0%} hunger")
        case GotWater(amount=a):
            parts.append(f"+{a:.0%} thirst")
        case Petted(happiness_increase=h) | Played(happiness_increase=h):
            parts.append(f"+{h:.0%} happiness")
        case Brushed(cleanliness_increase=c, happiness_increase=h):
            parts.append(f"+{c:.0%} cleanliness")
            parts.append(f"+{h:.0%} happiness")
        case CatRefusedBrushing(cleanliness_decrease=c, happiness_decrease=h):
            parts.append(f"-{c:.0%} cleanliness")
            parts.append(f"-{h:.0%} happiness")
        case (
            CatRefusedPetting(happiness_decrease=h)
            | CatBites(happiness_decrease=h)
            | CatScratches(happiness_decrease=h)
            | CatRefusedPlay(happiness_decrease=h)
        ):
            parts.append(f"-{h:.0%} happiness")
        case CatRefusedFood() | CatRefusedWater():
            pass
    return ", ".join(parts)


def render_reaction(cat_name: str, reaction: Reaction, mood: Mood) -> str:
    safe_name = _html.escape(cat_name)
    line = _REACTION_LINES[type(reaction)].format(name=safe_name)
    badge = MOOD_BADGES[mood]
    deltas = _format_deltas(reaction)
    suffix = f"\n<i>{deltas}</i>" if deltas else ""
    return f"{badge} {line}{suffix}"
