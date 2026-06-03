from pydantic import BaseModel, ConfigDict, Field


class Needs(BaseModel):
    # `populate_by_name` lets callers use the correct field name `happiness`,
    # while `validation_alias="hapiness"` keeps loading data persisted under the
    # original misspelled key (snapshots, hot-state cache, event payloads) — so
    # the rename needs no data migration.
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    # Base needs
    hunger: float = Field(default=0.5, ge=0, le=1)
    thirst: float = Field(default=0.5, ge=0, le=1)
    # A freshly-adopted cat is alert; sleepiness builds up while awake.
    sleepiness: float = Field(default=0.0, ge=0, le=1)

    # Emotional needs
    happiness: float = Field(default=0.5, ge=0, le=1, validation_alias="hapiness")

    # Hygiene needs
    cleanliness: float = Field(default=0.5, ge=0, le=1)
