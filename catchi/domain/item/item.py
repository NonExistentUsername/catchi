import uuid

from pydantic import BaseModel, ConfigDict, Field


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: uuid.UUID = Field(default_factory=uuid.uuid4)
