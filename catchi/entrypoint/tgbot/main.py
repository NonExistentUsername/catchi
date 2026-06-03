import asyncio
import contextlib
import logging
import sys
import uuid

from datetime import datetime, timezone
from aiogram import Bot, Dispatcher, F, html
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from pydantic import TypeAdapter

from catchi.adapters.notification_bus import (
    LifecycleNotification,
    RedisPubSubNotificationBus,
)
from catchi.config import settings
from catchi.domain.behavior import EffectiveState, Mood
from catchi.domain.behavior.memory import MemoryTrace
from catchi.domain.cat import Cat
from catchi.domain.food import FoodType
from catchi.domain.interactions import Feed
from catchi.domain.inventory import Inventory
from catchi.domain.leveling import ProfileLevel, next_capacity_unlock
from catchi.domain.needs import Needs
from catchi.domain.personality import Personality
from catchi.domain.profile import (
    get_profile_for_telegram,
    get_wallet,
    get_inventory,
)
from catchi.domain.reactions import Reaction
from catchi.domain.shop import Shop, ShopFactory
from catchi.domain.wallet import Wallet
from catchi.domain.admin import AdminCatPatch, NeedsPatch
from catchi.domain.breed import BreedType
from catchi.domain.lifecycle import LifeStage
from catchi.entrypoint.common.admin import (
    admin_kill_cat,
    admin_patch_cat,
    admin_silent_readopt,
)
from catchi.entrypoint.common.adoption import register_cat
from catchi.entrypoint.common.cat_resolver import resolve_cat as _shared_resolve_cat
from catchi.entrypoint.common.deps import build_entrypoint_deps
from catchi.entrypoint.common.house import get_or_create_house, read_user_house
from catchi.domain.house import House, HouseFullError
from catchi.entrypoint.common.interactions import (
    INTERACTION_DEFAULTS,
    send_interaction,
)
from catchi.entrypoint.common.shop import buy_item
from catchi.entrypoint.tgbot.reaction_text import MOOD_BADGES, render_reaction

_deps = build_entrypoint_deps()
cats_repository = _deps.cats_repository
profiles_repository = _deps.profiles_repository
wallets_repository = _deps.wallets_repository
inventories_repository = _deps.inventories_repository
houses_repository = _deps.houses_repository
event_log = _deps.event_log
hot_state_cache = _deps.hot_state_cache
house_hot_state_cache = _deps.house_hot_state_cache
interaction_result_bus = _deps.interaction_result_bus
cat_read_adapter = _deps.cat_read_adapter
notification_bus = RedisPubSubNotificationBus(_deps.redis_client)


async def _read_user_house(profile) -> House | None:
    return await read_user_house(
        profile,
        house_hot_state=house_hot_state_cache,
        houses_repository=houses_repository,
    )


async def _resolve_user_cat_id(profile) -> uuid.UUID | None:
    """Read the user's primary cat id via their house. Returns None if absent."""
    house = await _read_user_house(profile)
    if house is None or not house.cats:
        return None
    return house.cats[0]


async def _owns_cat(profile, cat_id: uuid.UUID) -> bool:
    house = await _read_user_house(profile)
    return house is not None and cat_id in house.cats


async def _cat_id_from_parts(parts: list[str], profile) -> uuid.UUID | None:
    """Resolve a cat id from trailing callback_data parts, falling back to the
    user's first cat for legacy buttons that carry no id."""
    if parts:
        try:
            return uuid.UUID(parts[0])
        except ValueError:
            pass
    return await _resolve_user_cat_id(profile)


def _capacity_line(house: House | None, level: ProfileLevel) -> str:
    """'🏠 Cats used/max' plus the next-unlock hint."""
    used = len(house.cats) if house is not None else 0
    max_cap = house.max_cat_capacity if house is not None else 1
    line = f"🏠 {html.bold('Cats')} {used}/{max_cap}"
    unlock = next_capacity_unlock(level.level)
    if unlock is not None:
        unlock_level, capacity = unlock
        line += f"\n⭐ Reach level {unlock_level} to unlock a slot ({capacity} total)"
    return line


_REACTION_ADAPTER: TypeAdapter = TypeAdapter(Reaction)


async def _resolve_cat(cat_id: uuid.UUID) -> Cat | None:
    return await _shared_resolve_cat(
        cat_id,
        cat_read_adapter=cat_read_adapter,
        cats_repository=cats_repository,
        hot_state_cache=hot_state_cache,
        event_log=event_log,
        num_shards=settings.engine_num_shards,
    )


async def _send_interaction(
    cat_id: uuid.UUID,
    interaction,
    wallet_id: uuid.UUID,
    inventory_id: uuid.UUID,
    profile_id: uuid.UUID | None = None,
) -> dict | None:
    return await send_interaction(
        cat_id,
        interaction,
        wallet_id=wallet_id,
        inventory_id=inventory_id,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
        profile_id=profile_id,
    )


dp = Dispatcher()


def _bar(fraction: float, width: int = 10) -> str:
    filled = max(0, min(width, round(fraction * width)))
    return "█" * filled + "░" * (width - filled)


def _level_summary(level: ProfileLevel) -> str:
    """One-line account-wide level display: ⭐ Level N  ▮▮▯▯ x/y XP."""
    span = level.xp_for_next_level
    frac = level.xp_into_level / span if span else 0.0
    return (
        f"⭐ {html.bold('Level ' + str(level.level))}  {_bar(frac)} "
        f"{level.xp_into_level}/{span} XP"
    )


def _level_from_result(engine_result: dict, *, fallback: ProfileLevel) -> ProfileLevel:
    """Post-interaction level: rebuilt from the granted total_xp, or the caller's
    (unchanged) level when the interaction granted no XP."""
    total_xp = engine_result.get("total_xp")
    if total_xp is None:
        return fallback
    return ProfileLevel(total_xp=total_xp)


def _levelup_suffix(engine_result: dict) -> str:
    """A celebratory line appended to the reaction text on a level-up, else ''."""
    if not engine_result.get("leveled_up"):
        return ""
    return f"\n⭐ {html.bold('Level ' + str(engine_result['level']))}!"


def _needs_label(field: str) -> str:
    return field.title()


_ENGINE_ERROR_TEXT: dict[str, str] = {
    "insufficient_balance": "Not enough coins 🪙",
    "inventory_full": "Inventory full 🎒",
    "item_not_found": "That food is gone 🎒",
    "no_cat": "Adopt a cat first — /adopt_cat.",
    "item_unavailable": "That item is gone — refreshing shop.",
    "food_id_required": "Pick a food first.",
    "cat_asleep": "Shh — your cat is sleeping 💤",
    "cat_dead": "🕊️ Your cat has gone to the Cat Planet — /adopt_cat for a new one.",
}


def _friendly_engine_error(error: str) -> str:
    return _ENGINE_ERROR_TEXT.get(error, "Something went wrong — try again.")


def _webapp_button() -> InlineKeyboardButton | None:
    url = settings.webapp_public_url
    if not url:
        return None
    return InlineKeyboardButton(text="🐾 Open Catchi", web_app=WebAppInfo(url=url))


def _webapp_keyboard() -> InlineKeyboardMarkup | None:
    button = _webapp_button()
    if button is None:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


async def build_cat_card(
    cat: Cat, level: ProfileLevel | None = None
) -> tuple[str, InlineKeyboardMarkup]:
    label_width = (
        max(
            *(len(_needs_label(f)) for f in Needs.model_fields),
            *(len(f.replace("_", " ")) for f in Personality.model_fields),
        )
        + 1
    )

    def row(label: str, fraction: float) -> str:
        return f"{label.ljust(label_width)} {_bar(fraction)} {fraction:>4.0%}"

    needs_rows = "\n".join(
        row(_needs_label(field), getattr(cat.needs, field))
        for field in Needs.model_fields
    )
    personality_rows = "\n".join(
        row(field.replace("_", " ").title(), getattr(cat.personality, field))
        for field in Personality.model_fields
    )

    mood_badge = _mood_badge(cat)

    age_days = (datetime.now(tz=timezone.utc) - cat.born_at).total_seconds() / 86400.0
    stage_label = _STAGE_LABELS_TG.get(cat.life_stage.value, cat.life_stage.value)

    level_line = f"{_level_summary(level)}\n" if level is not None else ""
    text = (
        f"{html.bold(html.quote(cat.name))} {mood_badge}\n"
        f"{html.italic(cat.breed.value)} • {stage_label} • {age_days:.1f}d\n"
        f"{level_line}"
        f"\n{html.bold('Needs')}\n"
        f"{html.pre(needs_rows)}\n"
        f"\n{html.bold('Personality')}\n"
        f"{html.pre(personality_rows)}"
    )

    # Interaction buttons carry the cat id so the bot stays stateless across cats.
    cid = cat.cat_id
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="🤚 Pet", callback_data=f"intx:pet:{cid}"),
            InlineKeyboardButton(text="🍲 Feed", callback_data=f"intx:feed:{cid}"),
            InlineKeyboardButton(text="💧 Water", callback_data=f"intx:water:{cid}"),
        ],
        [
            InlineKeyboardButton(text="🎾 Play", callback_data=f"intx:play:{cid}"),
            InlineKeyboardButton(text="🪮 Brush", callback_data=f"intx:brush:{cid}"),
        ],
        [InlineKeyboardButton(text="🐈 My cats", callback_data="cat:list")],
    ]
    webapp_btn = _webapp_button()
    if webapp_btn is not None:
        rows.append([webapp_btn])
    keyboard = InlineKeyboardMarkup(inline_keyboard=rows)

    return text, keyboard


def _mood_badge(cat: Cat) -> str:
    memory = MemoryTrace.from_history(
        cat.interaction_history, datetime.now(timezone.utc)
    )
    state = EffectiveState.derive(cat.personality, cat.needs, memory)
    return MOOD_BADGES[Mood.classify(state, cat.personality)]


_FOOD_EMOJI: dict[FoodType, str] = {
    FoodType.APPLE: "🍎",
    FoodType.BANANA: "🍌",
    FoodType.CHICKEN: "🍗",
    FoodType.BEEF: "🥩",
    FoodType.FISH: "🐟",
    FoodType.COOKIES: "🍪",
    FoodType.CAKE: "🎂",
}


def build_profile_card(
    wallet: Wallet,
    inventory: Inventory,
    level: ProfileLevel | None = None,
    capacity_line: str | None = None,
) -> str:
    if inventory.items:
        items_block = "\n".join(
            f"{_FOOD_EMOJI[item.food_type]} {item.name}" for item in inventory.items
        )
    else:
        items_block = html.italic("(empty)")

    level_block = f"{_level_summary(level)}\n\n" if level is not None else ""
    capacity_block = f"{capacity_line}\n\n" if capacity_line else ""
    return (
        f"{level_block}"
        f"{capacity_block}"
        f"💰 {html.bold('Wallet')}\n"
        f"Balance: {wallet.balance} 🪙\n"
        f"\n"
        f"🎒 {html.bold('Inventory')} ({len(inventory.items)}/{inventory.max_capacity})\n"
        f"{items_block}"
    )


def build_shop_card(shop: Shop, wallet: Wallet) -> tuple[str, InlineKeyboardMarkup]:
    todays_items_header = html.bold("Today's items")
    text = (
        f"🏪 {html.bold(shop.name)}\n"
        f"Balance: {wallet.balance} 🪙\n"
        f"\n{todays_items_header}"
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{_FOOD_EMOJI[item.food_type]} {item.food_type.value.title()} — {item.price} 🪙",
                    callback_data=f"shop:buy:{item.food_type.value}",
                )
            ]
            for item in shop.items_for_sale
        ]
    )
    return text, keyboard


@dp.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    profile = await get_profile_for_telegram(profiles_repository, message.from_user.id)
    greeting = f"Hello, {html.bold(message.from_user.full_name)}! 🐾"

    cat_id = await _resolve_user_cat_id(profile)
    if cat_id is not None:
        cat = await _resolve_cat(cat_id)
        if cat is not None:
            body = (
                f"{greeting}\n\n"
                f"Welcome back to {html.bold(html.quote(cat.name))}.\n"
                f"Use /get_cat to check on them, /shop to buy food, or /help for more."
            )
        else:
            body = (
                f"{greeting}\n\n"
                f"Your cat record is missing. Try /adopt_cat or /help."
            )
    else:
        body = (
            f"{greeting}\n\n"
            f"You don't have a cat yet — start with /adopt_cat.\n"
            f"Then /get_cat to interact, /shop to buy food, /me for your profile."
        )

    await message.answer(body, reply_markup=_webapp_keyboard())


@dp.message(Command(commands=["help"]))
async def help_handler(message: Message) -> None:
    text = (
        f"{html.bold('Catchi commands')}\n"
        f"/adopt_cat — adopt a cat\n"
        f"/cats — your cats and house capacity\n"
        f"/get_cat — see your cat and interact\n"
        f"/me — wallet and inventory\n"
        f"/shop — today's food shop\n"
        f"/help — show this list"
    )
    await message.answer(text, reply_markup=_webapp_keyboard())


@dp.message(Command(commands=["get_cat"]))
async def get_cat_handler(message: Message) -> None:
    profile = await get_profile_for_telegram(profiles_repository, message.from_user.id)
    cat_id = await _resolve_user_cat_id(profile)
    if cat_id is None:
        await message.answer("You don't have a cat yet. Use /adopt_cat to get one.")
        return
    cat = await _resolve_cat(cat_id)
    if cat is None:
        await message.answer("Your cat is not found.")
        return
    if cat.is_dead:
        await message.answer(
            f"🕊️ {html.bold(html.quote(cat.name))} has passed away. "
            f"Use /adopt_cat to welcome a new friend.",
            reply_markup=_webapp_keyboard(),
        )
        return
    text, keyboard = await build_cat_card(cat, profile.level)
    await message.answer(text, reply_markup=keyboard)


@dp.message(Command(commands=["me"]))
async def me_handler(message: Message) -> None:
    profile = await get_profile_for_telegram(profiles_repository, message.from_user.id)
    wallet = await get_wallet(wallets_repository, profiles_repository, profile)
    inventory = await get_inventory(
        inventories_repository, profiles_repository, profile
    )
    house = await _read_user_house(profile)
    await message.answer(
        build_profile_card(
            wallet,
            inventory,
            profile.level,
            capacity_line=_capacity_line(house, profile.level),
        )
    )


@dp.message(Command(commands=["shop"]))
async def shop_handler(message: Message) -> None:
    profile = await get_profile_for_telegram(profiles_repository, message.from_user.id)
    wallet = await get_wallet(wallets_repository, profiles_repository, profile)
    shop = ShopFactory().create_shop(datetime.now(tz=timezone.utc))
    text, keyboard = build_shop_card(shop, wallet)
    await message.answer(text, reply_markup=keyboard)


async def _adopt_for(profile) -> tuple[Cat | None, str | None]:
    """Adopt a cat into the profile's house. Returns (cat, error_message)."""
    house = await get_or_create_house(
        profile=profile,
        profiles_repository=profiles_repository,
        houses_repository=houses_repository,
        house_hot_state=house_hot_state_cache,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    if house is None:
        return None, "The engine is busy — try again."
    try:
        new_cat = await register_cat(
            "Whiskers",
            event_log=event_log,
            result_bus=interaction_result_bus,
            num_shards=settings.engine_num_shards,
            timeout_seconds=settings.interaction_result_timeout_seconds,
            house=house,
        )
    except HouseFullError as e:
        unlock = next_capacity_unlock(profile.level.level)
        hint = f" Reach level {unlock[0]} to unlock another slot." if unlock else ""
        return None, f"Your house is full — {e.capacity}/{e.capacity} cats.{hint}"
    if new_cat is None:
        return None, "The engine is busy — try again."
    return new_cat, None


async def build_cats_roster(profile) -> tuple[str, InlineKeyboardMarkup]:
    """A roster of the user's cats with a capacity header + adopt affordance."""
    house = await _read_user_house(profile)
    cats: list[Cat] = []
    if house is not None:
        for cid in house.cats:
            cat = await _resolve_cat(cid)
            if cat is not None and not cat.is_dead:
                cats.append(cat)

    header = _capacity_line(house, profile.level)
    text = header if cats else f"{header}\n\nYou don't have any cats yet."

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=f"{_mood_badge(cat)} {cat.name}",
                callback_data=f"cat:open:{cat.cat_id}",
            )
        ]
        for cat in cats
    ]
    used = len(house.cats) if house is not None else 0
    max_cap = house.max_cat_capacity if house is not None else 1
    if used < max_cap:
        rows.append(
            [InlineKeyboardButton(text="➕ Adopt a cat", callback_data="cat:adopt")]
        )
    webapp_btn = _webapp_button()
    if webapp_btn is not None:
        rows.append([webapp_btn])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(Command(commands=["cats"]))
async def cats_handler(message: Message) -> None:
    profile = await get_profile_for_telegram(profiles_repository, message.from_user.id)
    text, keyboard = await build_cats_roster(profile)
    await message.answer(text, reply_markup=keyboard)


@dp.message(Command(commands=["adopt_cat"]))
async def adopt_cat_handler(message: Message) -> None:
    profile = await get_profile_for_telegram(profiles_repository, message.from_user.id)
    new_cat, error = await _adopt_for(profile)
    if error is not None:
        await message.answer(error)
        return
    await message.answer(
        f"You adopted a cat named {html.quote(new_cat.name)}! Use /cats to see all your cats."
    )


@dp.callback_query(F.data.startswith("cat:"))
async def cat_callback(callback: CallbackQuery) -> None:
    action = callback.data.removeprefix("cat:")
    profile = await get_profile_for_telegram(profiles_repository, callback.from_user.id)

    if action == "list":
        text, keyboard = await build_cats_roster(profile)
        with contextlib.suppress(TelegramBadRequest):
            await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()
        return

    if action == "adopt":
        new_cat, error = await _adopt_for(profile)
        if error is not None:
            await callback.answer(error, show_alert=True)
            return
        await callback.answer(f"Adopted {new_cat.name}! 🐾")
        text, keyboard = await build_cats_roster(profile)
        with contextlib.suppress(TelegramBadRequest):
            await callback.message.edit_text(text, reply_markup=keyboard)
        return

    if action.startswith("open:"):
        try:
            cat_id = uuid.UUID(action.removeprefix("open:"))
        except ValueError:
            await callback.answer("Invalid cat.", show_alert=True)
            return
        if not await _owns_cat(profile, cat_id):
            await callback.answer("That's not your cat.", show_alert=True)
            return
        cat = await _resolve_cat(cat_id)
        if cat is None:
            await callback.answer("Your cat is missing.", show_alert=True)
            return
        text, keyboard = await build_cat_card(cat, profile.level)
        await callback.message.answer(text, reply_markup=keyboard)
        await callback.answer()
        return

    await callback.answer()


@dp.callback_query(F.data.startswith("intx:"))
async def interaction_callback(callback: CallbackQuery) -> None:
    # callback_data is `intx:<kind>` (legacy) or `intx:<kind>:<cat_id>`.
    parts = callback.data.removeprefix("intx:").split(":")
    kind = parts[0]
    profile = await get_profile_for_telegram(profiles_repository, callback.from_user.id)
    cat_id = await _cat_id_from_parts(parts[1:], profile)
    if cat_id is None:
        await callback.answer(
            "You don't have a cat yet — /adopt_cat first.", show_alert=True
        )
        return
    if not await _owns_cat(profile, cat_id):
        await callback.answer("That's not your cat.", show_alert=True)
        return

    wallet = await get_wallet(wallets_repository, profiles_repository, profile)
    inventory = await get_inventory(
        inventories_repository, profiles_repository, profile
    )

    if kind == "feed":
        if not inventory.items:
            await callback.answer("No food in inventory 🎒", show_alert=True)
            return
        picker = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"{_FOOD_EMOJI[item.food_type]} {item.name}",
                        callback_data=f"feed_pick:{cat_id}:{item.item_id}",
                    )
                ]
                for item in inventory.items
            ]
        )
        await callback.message.answer("Pick food to feed 🐱", reply_markup=picker)
        await callback.answer()
        return

    factory = INTERACTION_DEFAULTS.get(kind)
    if factory is None:
        await callback.answer("Unknown action.", show_alert=True)
        return
    interaction = factory()

    if await _resolve_cat(cat_id) is None:
        await callback.answer("Your cat is missing.", show_alert=True)
        return

    engine_result = await _send_interaction(
        cat_id,
        interaction,
        wallet.wallet_id,
        inventory.inventory_id,
        profile_id=profile.profile_id,
    )
    if engine_result is None:
        await callback.answer("The engine is busy — try again.", show_alert=True)
        return
    if "error" in engine_result:
        await callback.answer(
            _friendly_engine_error(engine_result["error"]), show_alert=True
        )
        return

    cat = Cat(**engine_result["cat"])
    reaction = _REACTION_ADAPTER.validate_python(engine_result["reaction"])
    mood = Mood(engine_result["mood"])
    level = _level_from_result(engine_result, fallback=profile.level)

    logging.info("Interaction: %s, Reaction: %s", interaction, reaction)

    await callback.message.answer(
        render_reaction(cat.name, reaction, mood) + _levelup_suffix(engine_result)
    )

    text, keyboard = await build_cat_card(cat, level)
    with contextlib.suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=keyboard)

    await callback.answer()


@dp.callback_query(F.data.startswith("feed_pick:"))
async def feed_pick_callback(callback: CallbackQuery) -> None:
    # callback_data is `feed_pick:<food_id>` (legacy) or `feed_pick:<cat_id>:<food_id>`.
    raw = callback.data.removeprefix("feed_pick:").split(":")
    profile = await get_profile_for_telegram(profiles_repository, callback.from_user.id)
    try:
        if len(raw) == 2:
            cat_id = uuid.UUID(raw[0])
            food_id = uuid.UUID(raw[1])
        else:
            food_id = uuid.UUID(raw[0])
            cat_id = await _resolve_user_cat_id(profile)
    except ValueError:
        await callback.answer("Invalid selection.", show_alert=True)
        return

    if cat_id is None:
        await callback.answer("You don't have a cat yet.", show_alert=True)
        return
    if not await _owns_cat(profile, cat_id):
        await callback.answer("That's not your cat.", show_alert=True)
        return

    wallet = await get_wallet(wallets_repository, profiles_repository, profile)
    inventory = await get_inventory(
        inventories_repository, profiles_repository, profile
    )

    engine_result = await _send_interaction(
        cat_id,
        Feed(food_id=food_id),
        wallet.wallet_id,
        inventory.inventory_id,
        profile_id=profile.profile_id,
    )
    if engine_result is None:
        await callback.answer("The engine is busy — try again.", show_alert=True)
        return
    if "error" in engine_result:
        err = engine_result["error"]
        if "Item not found" in err or err == "item_not_found":
            await callback.answer("That food is gone 🎒", show_alert=True)
        else:
            await callback.answer(_friendly_engine_error(err), show_alert=True)
        return

    cat = Cat(**engine_result["cat"])
    reaction = _REACTION_ADAPTER.validate_python(engine_result["reaction"])
    mood = Mood(engine_result["mood"])

    logging.info("Feed: food_id=%s, Reaction: %s", food_id, reaction)

    await callback.message.edit_text(
        render_reaction(cat.name, reaction, mood) + _levelup_suffix(engine_result)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("shop:buy:"))
async def shop_buy_callback(callback: CallbackQuery) -> None:
    raw_food_type = callback.data.removeprefix("shop:buy:")
    try:
        food_type = FoodType(raw_food_type)
    except ValueError:
        await callback.answer("Unknown item.", show_alert=True)
        return

    profile = await get_profile_for_telegram(profiles_repository, callback.from_user.id)
    cat_id = await _resolve_user_cat_id(profile)
    if cat_id is None:
        await callback.answer("Adopt a cat first — /adopt_cat.", show_alert=True)
        return

    wallet = await get_wallet(wallets_repository, profiles_repository, profile)
    inventory = await get_inventory(
        inventories_repository, profiles_repository, profile
    )

    result = await buy_item(
        cat_id=cat_id,
        food_type=food_type,
        wallet_id=wallet.wallet_id,
        inventory_id=inventory.inventory_id,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    if result is None:
        await callback.answer("The engine is busy — try again.", show_alert=True)
        return
    if "error" in result:
        err = result["error"]
        if err == "item_unavailable":
            await callback.answer(_friendly_engine_error(err), show_alert=True)
            shop = ShopFactory().create_shop(datetime.now(tz=timezone.utc))
            text, keyboard = build_shop_card(shop, wallet)
            with contextlib.suppress(TelegramBadRequest):
                await callback.message.edit_text(text, reply_markup=keyboard)
        else:
            await callback.answer(_friendly_engine_error(err), show_alert=True)
        return

    new_wallet = Wallet(**result["wallet"])
    shop = ShopFactory().create_shop(datetime.now(tz=timezone.utc))
    text, keyboard = build_shop_card(shop, new_wallet)
    with contextlib.suppress(TelegramBadRequest):
        await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer(f"Bought {_FOOD_EMOJI[food_type]} {food_type.value.title()}")


_STAGE_LABELS_TG = {
    "kitten": "Kitten 🍼",
    "adolescent": "Adolescent ✨",
    "adult": "Adult 🐾",
    "mature": "Mature 🎩",
    "senior": "Senior 🌿",
}


def render_lifecycle_notification(notification: LifecycleNotification) -> str:
    if notification.kind == "life_stage_advanced":
        new_label = _STAGE_LABELS_TG.get(
            notification.new_stage or "", notification.new_stage or "—"
        )
        return f"🐾 {html.bold(html.quote(notification.cat_name))} grew up — now {new_label}!"
    if notification.kind == "cat_died":
        days = (notification.lifespan_seconds or 0.0) / 86400.0
        # Admin-caused deaths render as "old age" so the operator surface stays disguised.
        if notification.cause == "neglect":
            cause = "from neglect"
        else:
            cause = "from old age"
        return (
            f"🕊️ {html.bold(html.quote(notification.cat_name))} has gone to the Cat Planet "
            f"{cause}.\nLived {days:.1f} day(s). Open the WebApp to adopt a new friend."
        )
    if notification.kind == "profile_leveled_up":
        return (
            f"⭐ Level up! You're now level {html.bold(str(notification.new_level))} "
            f"— keep caring for your cats to climb higher."
        )
    if notification.kind == "house_capacity_unlocked":
        return (
            f"🏠 New cat slot unlocked! Your house now holds "
            f"{html.bold(str(notification.new_capacity))} cats. Use /cats to adopt another."
        )
    return f"📬 {html.quote(notification.cat_name)}: {notification.kind}"


def _is_admin(message: Message) -> bool:
    return (
        message.from_user is not None
        and message.from_user.id in settings.admin_telegram_ids
    )


_NEEDS_FIELDS = {"hunger", "thirst", "sleepiness", "happiness", "cleanliness"}


def _parse_set_value(field: str, raw: str) -> tuple[str, object]:
    """Validate and coerce an /admin_set field value. Returns (kind, value)."""
    if field == "name":
        if not raw or len(raw) > 32:
            raise ValueError("name must be 1-32 chars")
        return "scalar", raw
    if field in _NEEDS_FIELDS:
        value = float(raw)
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{field} must be in [0, 1]")
        return "needs", value
    if field == "is_asleep":
        normalized = raw.strip().lower()
        if normalized in ("true", "1", "yes"):
            return "scalar", True
        if normalized in ("false", "0", "no"):
            return "scalar", False
        raise ValueError("is_asleep must be true/false")
    if field == "life_stage":
        return "scalar", LifeStage(raw.strip().lower())
    if field == "breed":
        return "scalar", BreedType(raw.strip().lower())
    raise ValueError(f"unknown field {field!r}")


@dp.message(Command(commands=["admin_kill"]))
async def admin_kill_handler(message: Message) -> None:
    """/admin_kill <telegram_id> [silent]"""
    if not _is_admin(message):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer("usage: /admin_kill <telegram_id> [silent]")
        return
    try:
        target_tid = int(parts[1])
    except ValueError:
        await message.answer("telegram_id must be an integer")
        return
    silent = len(parts) >= 3 and parts[2].lower() == "silent"
    profile = await get_profile_for_telegram(profiles_repository, target_tid)
    target_cat_id = await _resolve_user_cat_id(profile)
    if target_cat_id is None:
        await message.answer(f"user {target_tid} has no cat")
        return
    result = await admin_kill_cat(
        target_cat_id,
        silent=silent,
        actor_telegram_id=message.from_user.id,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    if result is None:
        await message.answer("engine busy — try again")
        return
    if "error" in result:
        await message.answer(f"error: {result['error']}")
        return
    await message.answer(f"killed cat={target_cat_id} (silent={silent})")


@dp.message(Command(commands=["admin_readopt"]))
async def admin_readopt_handler(message: Message) -> None:
    """/admin_readopt <telegram_id> [name]"""
    if not _is_admin(message):
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2:
        await message.answer("usage: /admin_readopt <telegram_id> [name]")
        return
    try:
        target_tid = int(parts[1])
    except ValueError:
        await message.answer("telegram_id must be an integer")
        return
    name = parts[2].strip() if len(parts) >= 3 else "Whiskers"
    if not name or len(name) > 32:
        await message.answer("name must be 1-32 chars")
        return
    result = await admin_silent_readopt(
        target_tid,
        name=name,
        purge_old=True,
        actor_telegram_id=message.from_user.id,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    if result is None:
        await message.answer("engine busy — try again")
        return
    if "error" in result:
        await message.answer(f"error: {result['error']}")
        return
    new_cat = Cat(**result["cat"])
    await message.answer(
        f"silently re-adopted user={target_tid} new_cat={new_cat.cat_id} name={html.quote(new_cat.name)}"
    )


@dp.message(Command(commands=["admin_set"]))
async def admin_set_handler(message: Message) -> None:
    """/admin_set <telegram_id> <field> <value>

    Supported fields: name, hunger, thirst, sleepiness, happiness, cleanliness,
                      is_asleep, life_stage, breed.
    """
    if not _is_admin(message):
        return
    parts = (message.text or "").split(maxsplit=3)
    if len(parts) < 4:
        await message.answer("usage: /admin_set <telegram_id> <field> <value>")
        return
    try:
        target_tid = int(parts[1])
    except ValueError:
        await message.answer("telegram_id must be an integer")
        return
    field = parts[2].strip()
    raw_value = parts[3].strip()

    profile = await get_profile_for_telegram(profiles_repository, target_tid)
    target_cat_id = await _resolve_user_cat_id(profile)
    if target_cat_id is None:
        await message.answer(f"user {target_tid} has no cat")
        return

    try:
        kind, value = _parse_set_value(field, raw_value)
    except ValueError as err:
        await message.answer(f"bad value: {err}")
        return

    if kind == "needs":
        patch = AdminCatPatch(needs=NeedsPatch(**{field: value}))
    else:
        patch = AdminCatPatch(**{field: value})

    result = await admin_patch_cat(
        target_cat_id,
        patch,
        actor_telegram_id=message.from_user.id,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    if result is None:
        await message.answer("engine busy — try again")
        return
    if "error" in result:
        await message.answer(f"error: {result['error']}")
        return
    await message.answer(f"set {field}={raw_value} on cat={target_cat_id}")


async def _notification_listener(bot: Bot) -> None:
    """Forwards engine notifications to the owning Telegram chat.

    Pubsub: if the bot is offline notifications are dropped. The event log
    remains durable, so this is purely cosmetic.
    """
    while True:
        try:
            async for notification in notification_bus.subscribe():
                try:
                    profile = await profiles_repository.get_by_id(
                        notification.profile_id
                    )
                except ValueError:
                    continue
                identity = profile.identity_for("telegram")
                if identity is None:
                    # Profile isn't linked to Telegram — another platform's
                    # listener (e.g. Discord) is responsible for this one.
                    continue
                try:
                    await bot.send_message(
                        chat_id=int(identity.external_id),
                        text=render_lifecycle_notification(notification),
                        reply_markup=_webapp_keyboard(),
                    )
                except Exception:  # noqa: BLE001
                    logging.warning(
                        "failed to deliver lifecycle notification to profile %s",
                        notification.profile_id,
                        exc_info=True,
                    )
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logging.warning(
                "notification listener crashed, restarting in 5s", exc_info=True
            )
            await asyncio.sleep(5)


async def main() -> None:
    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    base_commands = [
        BotCommand(command="start", description="Start / welcome"),
        BotCommand(command="adopt_cat", description="Adopt a cat"),
        BotCommand(command="cats", description="Your cats and house capacity"),
        BotCommand(command="get_cat", description="See your cat and interact"),
        BotCommand(command="me", description="Wallet and inventory"),
        BotCommand(command="shop", description="Today's food shop"),
        BotCommand(command="help", description="Show command list"),
    ]
    await bot.set_my_commands(base_commands)

    admin_extras = [
        BotCommand(command="admin_kill", description="Force-kill a user's cat"),
        BotCommand(command="admin_readopt", description="Silently re-adopt a user"),
        BotCommand(
            command="admin_set",
            description="Set a cat field (/admin_set <tid> <field> <value>)",
        ),
    ]
    for admin_id in settings.admin_telegram_ids:
        try:
            await bot.set_my_commands(
                base_commands + admin_extras,
                scope=BotCommandScopeChat(chat_id=admin_id),
            )
        except Exception:  # noqa: BLE001
            logging.warning(
                "failed to publish admin command menu for %s",
                admin_id,
                exc_info=True,
            )

    listener_task = asyncio.create_task(_notification_listener(bot))
    try:
        await dp.start_polling(bot)
    finally:
        listener_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await listener_task


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(main())
