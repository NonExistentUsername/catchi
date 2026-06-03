from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl


class InvalidInitData(Exception):
    pass


@dataclass(frozen=True)
class TelegramUser:
    telegram_id: int
    first_name: str
    username: str | None


def _compute_hash(bot_token: str, data_check_string: str) -> str:
    secret_key = hmac.new(
        b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256
    ).digest()
    return hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def validate_init_data(
    init_data: str, bot_token: str, max_age_seconds: int = 24 * 60 * 60
) -> TelegramUser:
    if not init_data:
        raise InvalidInitData("Missing initData")

    pairs = parse_qsl(init_data, keep_blank_values=True)
    data = dict(pairs)

    received_hash = data.pop("hash", None)
    if not received_hash:
        raise InvalidInitData("Missing hash")

    data_check_string = "\n".join(f"{k}={data[k]}" for k in sorted(data))
    expected_hash = _compute_hash(bot_token, data_check_string)
    if not hmac.compare_digest(expected_hash, received_hash):
        raise InvalidInitData("Invalid hash")

    auth_date = data.get("auth_date")
    if auth_date is None:
        raise InvalidInitData("Missing auth_date")
    try:
        auth_ts = int(auth_date)
    except ValueError as err:
        raise InvalidInitData("Bad auth_date") from err
    if time.time() - auth_ts > max_age_seconds:
        raise InvalidInitData("Stale initData")

    raw_user = data.get("user")
    if not raw_user:
        raise InvalidInitData("Missing user")
    try:
        user_payload = json.loads(raw_user)
    except json.JSONDecodeError as err:
        raise InvalidInitData("Bad user payload") from err

    tg_id = user_payload.get("id")
    if not isinstance(tg_id, int):
        raise InvalidInitData("Missing user.id")

    return TelegramUser(
        telegram_id=tg_id,
        first_name=user_payload.get("first_name", ""),
        username=user_payload.get("username"),
    )


def build_init_data(bot_token: str, user: dict, auth_date: int | None = None) -> str:
    """Test helper: build a signed initData string for a fake user."""
    if auth_date is None:
        auth_date = int(time.time())
    data = {
        "auth_date": str(auth_date),
        "query_id": "test-query",
        "user": json.dumps(user, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{k}={data[k]}" for k in sorted(data))
    computed_hash = _compute_hash(bot_token, data_check_string)
    data["hash"] = computed_hash
    return "&".join(f"{k}={v}" for k, v in data.items())
