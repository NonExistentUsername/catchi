from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    telegram_bot_token: str = Field(min_length=1)

    data_dir: str = "data"

    webapp_host: str = "0.0.0.0"
    webapp_port: int = 8080
    webapp_public_url: str = ""

    redis_url: str = "redis://localhost:6379/0"

    engine_num_shards: int = 1
    engine_shard_index: int = 0
    engine_tick_hz: int = 20
    engine_snapshot_every_n_ticks: int = 1200
    engine_stream_maxlen: int = 50_000
    engine_base_lifespan_days: float = 45.0
    interaction_result_timeout_seconds: float = 2.0

    # NoDecode skips pydantic-settings' JSON pre-parsing so we can accept a
    # plain comma-separated env var like ADMIN_TELEGRAM_IDS=12345,67890.
    admin_telegram_ids: Annotated[frozenset[int], NoDecode] = Field(
        default_factory=frozenset
    )

    @field_validator("admin_telegram_ids", mode="before")
    @classmethod
    def _parse_admin_ids(cls, v):
        if v is None or v == "":
            return frozenset()
        if isinstance(v, str):
            return frozenset(int(x.strip()) for x in v.split(",") if x.strip())
        return v


settings = Settings()
