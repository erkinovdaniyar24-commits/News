from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder


def kb_start() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🚀 Начать")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def kb_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📌 Basket 1 — Работа"), KeyboardButton(text="🌍 Basket 2 — Интересы")],
            [KeyboardButton(text="📂 История"),            KeyboardButton(text="⚙️ Мой профиль")],
        ],
        resize_keyboard=True,
    )


def kb_skip() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⏭ Пропустить")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def kb_confirm() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(text="✅ Сохранить", callback_data="profile_confirm"))
    builder.add(InlineKeyboardButton(text="✏️ Изменить", callback_data="profile_edit"))
    return builder.as_markup()


def kb_history(entries: list[dict]) -> InlineKeyboardMarkup:
    """Inline keyboard: one button per history entry."""
    builder = InlineKeyboardBuilder()
    for entry in entries:
        from datetime import datetime
        dt = datetime.fromisoformat(entry["created_at"]).strftime("%d.%m %H:%M")
        label = f"{'📌' if entry['basket'] == 'basket1' else '🌍'} {dt}"
        builder.add(InlineKeyboardButton(
            text=label,
            callback_data=f"history:{entry['id']}",
        ))
    builder.adjust(1)
    return builder.as_markup()


def kb_back_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(text="◀️ Главное меню", callback_data="back_menu"))
    return builder.as_markup()
