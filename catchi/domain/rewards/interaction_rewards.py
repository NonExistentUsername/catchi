from catchi.domain.interactions import Pet, Play, Feed, GiveWater, Brush, Interaction


def get_success_interaction_reward(interaction: Interaction) -> int:
    if isinstance(interaction, Pet):
        return 2
    elif isinstance(interaction, Play):
        return 3
    elif isinstance(interaction, Feed):
        return 1
    elif isinstance(interaction, GiveWater):
        return 2
    elif isinstance(interaction, Brush):
        return 3
    else:
        raise ValueError(f"Unknown interaction type: {type(interaction)}")
