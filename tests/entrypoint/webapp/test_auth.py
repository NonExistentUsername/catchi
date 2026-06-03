import json
import time

import pytest

from catchi.entrypoint.webapp.auth import (
    InvalidInitData,
    build_init_data,
    validate_init_data,
)


BOT_TOKEN = "123456:TEST_TOKEN_abcDEF"


def test_validate_init_data_accepts_signed_payload():
    init_data = build_init_data(BOT_TOKEN, {"id": 42, "first_name": "Ada"})
    user = validate_init_data(init_data, BOT_TOKEN)
    assert user.telegram_id == 42
    assert user.first_name == "Ada"


def test_validate_init_data_rejects_tampered_hash():
    init_data = build_init_data(BOT_TOKEN, {"id": 42, "first_name": "Ada"})
    tampered = init_data[:-4] + "dead"
    with pytest.raises(InvalidInitData):
        validate_init_data(tampered, BOT_TOKEN)


def test_validate_init_data_rejects_modified_user():
    init_data = build_init_data(BOT_TOKEN, {"id": 42, "first_name": "Ada"})
    replacement = "user=" + json.dumps({"id": 9999, "first_name": "Evil"})
    mutated = init_data.replace(
        "user=" + init_data.split("user=")[1].split("&")[0],
        replacement,
    )
    with pytest.raises(InvalidInitData):
        validate_init_data(mutated, BOT_TOKEN)


def test_validate_init_data_rejects_wrong_token():
    init_data = build_init_data(BOT_TOKEN, {"id": 42, "first_name": "Ada"})
    with pytest.raises(InvalidInitData):
        validate_init_data(init_data, "different-token")


def test_validate_init_data_rejects_stale_payload():
    stale_ts = int(time.time()) - (2 * 24 * 60 * 60)
    init_data = build_init_data(
        BOT_TOKEN, {"id": 42, "first_name": "Ada"}, auth_date=stale_ts
    )
    with pytest.raises(InvalidInitData):
        validate_init_data(init_data, BOT_TOKEN)


def test_validate_init_data_rejects_empty():
    with pytest.raises(InvalidInitData):
        validate_init_data("", BOT_TOKEN)
