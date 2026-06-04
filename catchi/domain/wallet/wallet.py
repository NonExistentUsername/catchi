from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class Wallet(BaseModel):
    model_config = ConfigDict(frozen=True)

    wallet_id: uuid.UUID = Field(default_factory=uuid.uuid4)

    balance: int = Field(0, ge=0)

    def add(self, amount: int) -> Wallet:
        if amount < 0:
            raise ValueError("Amount must be non-negative.")

        return self.model_copy(update={"balance": self.balance + amount})

    def subtract(self, amount: int) -> Wallet:
        if amount < 0:
            raise ValueError("Amount must be non-negative.")

        if self.balance < amount:
            raise ValueError("Insufficient balance.")

        return self.model_copy(update={"balance": self.balance - amount})
