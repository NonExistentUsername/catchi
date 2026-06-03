from pydantic import BaseModel, ConfigDict, Field


class Personality(BaseModel):
    model_config = ConfigDict(frozen=True)

    playfulness: float = Field(default=0, ge=0, le=1)
    fearfulness: float = Field(default=0, ge=0, le=1)
    human_sociability: float = Field(default=0, ge=0, le=1)
    cat_sociability: float = Field(default=0, ge=0, le=1)
    aggression: float = Field(default=0, ge=0, le=1)
    grooming: float = Field(default=0, ge=0, le=1)
    litterbox_tendency: float = Field(default=0, ge=0, le=1)


class PersonalityInfluence(BaseModel):
    model_config = ConfigDict(frozen=True)

    strength: float = Field(default=0, ge=0, le=1)

    playfulness: float = Field(default=0, ge=-1, le=1)
    fearfulness: float = Field(default=0, ge=-1, le=1)
    human_sociability: float = Field(default=0, ge=-1, le=1)
    cat_sociability: float = Field(default=0, ge=-1, le=1)
    aggression: float = Field(default=0, ge=-1, le=1)
    grooming: float = Field(default=0, ge=-1, le=1)
    litterbox_tendency: float = Field(default=0, ge=-1, le=1)

    @staticmethod
    def apply_value(
        base_value: float, influence_value: float, strength: float
    ) -> float:
        return max(0, min(1, base_value + influence_value * strength))

    def apply_to_personality(self, personality: Personality) -> Personality:
        return Personality(
            playfulness=self.apply_value(
                personality.playfulness, self.playfulness, self.strength
            ),
            fearfulness=self.apply_value(
                personality.fearfulness, self.fearfulness, self.strength
            ),
            human_sociability=self.apply_value(
                personality.human_sociability, self.human_sociability, self.strength
            ),
            cat_sociability=self.apply_value(
                personality.cat_sociability, self.cat_sociability, self.strength
            ),
            aggression=self.apply_value(
                personality.aggression, self.aggression, self.strength
            ),
            grooming=self.apply_value(
                personality.grooming, self.grooming, self.strength
            ),
            litterbox_tendency=self.apply_value(
                personality.litterbox_tendency, self.litterbox_tendency, self.strength
            ),
        )
