import uuid

from catchi.adapters.notification_bus import LifecycleNotification
from catchi.domain.food import FoodType
from catchi.domain.house import House
from catchi.domain.inventory import Inventory
from catchi.domain.leveling import ProfileLevel
from catchi.domain.leveling.curve import BASE_XP_PER_LEVEL
from catchi.domain.leveling import total_xp_for_level
from catchi.domain.shop.shop import ItemForSale, Shop
from catchi.domain.wallet import Wallet
from catchi.domain.cat import CatFactory
from catchi.entrypoint.tgbot.main import (
    _capacity_line,
    _cat_id_from_parts,
    _level_from_result,
    _level_summary,
    _levelup_suffix,
    build_cat_card,
    build_profile_card,
    build_shop_card,
    render_lifecycle_notification,
)


def test_level_summary_shows_level_and_xp_progress() -> None:
    # total_xp 25 → level 2 (needs 20), 5 XP into a 40-XP level span.
    text = _level_summary(ProfileLevel(total_xp=25))
    assert "Level 2" in text
    assert "5/40 XP" in text


def test_build_profile_card_includes_level_block() -> None:
    text = build_profile_card(Wallet(balance=7), Inventory(), ProfileLevel(total_xp=25))
    assert "Level 2" in text
    assert "Balance: 7 🪙" in text


def test_build_profile_card_without_level_omits_block() -> None:
    text = build_profile_card(Wallet(balance=7), Inventory())
    assert "Level" not in text


def test_capacity_line_shows_usage_and_unlock_hint() -> None:
    house = House(profile_id=uuid.uuid4(), max_cat_capacity=2).add_cat(uuid.uuid4())
    line = _capacity_line(house, ProfileLevel(total_xp=0))
    assert "1/2" in line
    assert "level 5" in line  # next unlock hint


def test_capacity_line_no_hint_when_fully_unlocked() -> None:
    house = House(profile_id=uuid.uuid4(), max_cat_capacity=3)
    line = _capacity_line(house, ProfileLevel(total_xp=total_xp_for_level(10)))
    assert "0/3" in line
    assert "Reach level" not in line


def test_build_profile_card_includes_capacity_line() -> None:
    text = build_profile_card(
        Wallet(balance=1), Inventory(), capacity_line="🏠 Cats 2/3"
    )
    assert "2/3" in text


async def test_cat_id_from_parts_uses_embedded_id() -> None:
    cat_id = uuid.uuid4()
    assert await _cat_id_from_parts([str(cat_id)], profile=None) == cat_id


def test_render_house_capacity_unlocked_notification() -> None:
    notification = LifecycleNotification(
        kind="house_capacity_unlocked",
        profile_id=uuid.uuid4(),
        cat_name="",
        breed="",
        new_capacity=2,
    )
    text = render_lifecycle_notification(notification)
    assert "slot unlocked" in text
    assert "2" in text


def test_level_from_result_uses_grant_or_falls_back() -> None:
    fallback = ProfileLevel(total_xp=0)  # level 1
    # No XP granted (failed interaction) → keep the caller's level.
    assert _level_from_result({"total_xp": None}, fallback=fallback).level == 1
    # XP granted → rebuild from the new total.
    assert (
        _level_from_result({"total_xp": BASE_XP_PER_LEVEL}, fallback=fallback).level
        == 2
    )


def test_levelup_suffix_only_on_level_up() -> None:
    assert _levelup_suffix({"leveled_up": False, "level": 1}) == ""
    suffix = _levelup_suffix({"leveled_up": True, "level": 3})
    assert "Level 3" in suffix


def test_build_shop_card_renders_balance_and_one_button_per_item() -> None:
    shop = Shop(
        items_for_sale=[
            ItemForSale(food_type=FoodType.APPLE, price=2),
            ItemForSale(food_type=FoodType.FISH, price=10),
        ]
    )
    wallet = Wallet(balance=42)

    text, keyboard = build_shop_card(shop, wallet)

    assert "Balance: 42 🪙" in text
    assert shop.name in text

    rows = keyboard.inline_keyboard
    assert len(rows) == 2
    assert len(rows[0]) == 1 and len(rows[1]) == 1

    apple_button = rows[0][0]
    assert apple_button.callback_data == "shop:buy:apple"
    assert "🍎" in apple_button.text
    assert "2 🪙" in apple_button.text
    assert "Apple" in apple_button.text

    fish_button = rows[1][0]
    assert fish_button.callback_data == "shop:buy:fish"
    assert "🐟" in fish_button.text
    assert "10 🪙" in fish_button.text


def test_render_lifecycle_notification_for_stage_advance() -> None:
    notification = LifecycleNotification(
        kind="life_stage_advanced",
        profile_id=uuid.uuid4(),
        cat_name="Mochi",
        breed="Persian",
        previous_stage="kitten",
        new_stage="adolescent",
    )

    text = render_lifecycle_notification(notification)

    assert "Mochi" in text
    assert "Adolescent" in text


def test_render_lifecycle_notification_for_death_old_age() -> None:
    notification = LifecycleNotification(
        kind="cat_died",
        profile_id=uuid.uuid4(),
        cat_name="Mochi",
        breed="Persian",
        lifespan_seconds=44 * 86400.0,
        cause="old_age",
    )

    text = render_lifecycle_notification(notification)

    assert "Mochi" in text
    assert "Cat Planet" in text
    assert "old age" in text
    assert "44.0" in text


def test_render_lifecycle_notification_for_death_neglect() -> None:
    notification = LifecycleNotification(
        kind="cat_died",
        profile_id=uuid.uuid4(),
        cat_name="Mochi",
        breed="Persian",
        lifespan_seconds=10 * 86400.0,
        cause="neglect",
    )

    text = render_lifecycle_notification(notification)
    assert "neglect" in text


def test_render_lifecycle_notification_for_level_up() -> None:
    notification = LifecycleNotification(
        kind="profile_leveled_up",
        profile_id=uuid.uuid4(),
        cat_name="Mochi",
        breed="Persian",
        new_level=3,
        total_xp=120,
    )

    text = render_lifecycle_notification(notification)
    assert "Level up" in text
    assert "3" in text


def test_render_lifecycle_notification_escapes_html_in_cat_name() -> None:
    notification = LifecycleNotification(
        kind="life_stage_advanced",
        profile_id=uuid.uuid4(),
        cat_name="<img src=x onerror=alert(1)> & co",
        breed="Persian",
        previous_stage="kitten",
        new_stage="adolescent",
    )

    text = render_lifecycle_notification(notification)

    # The user-controlled name must be HTML-escaped so Telegram doesn't reject
    # or render it as markup.
    assert "&lt;img" in text
    assert "&amp;" in text
    assert "<img" not in text


async def test_build_cat_card_escapes_html_in_cat_name() -> None:
    cat = CatFactory().create_cat(name="<b>x</b> & <img>", seed=1)

    text, _keyboard = await build_cat_card(cat)

    assert "&lt;b&gt;" in text
    assert "&amp;" in text
    # The raw user tags must never appear unescaped in the HTML message.
    assert "<b>x</b>" not in text
    assert "<img>" not in text
