from __future__ import annotations

import fakeredis.aioredis
import pytest


@pytest.fixture
async def redis():
    client = fakeredis.aioredis.FakeRedis()
    yield client
    await client.aclose()
