"""
Main menu handlers: Basket 1, Basket 2, History, Profile.
Calls FastAPI directly (http://app:8000) — no logic duplication.
"""
import json
import httpx
from datetime import datetime

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery

from bot.db import get_tg_user, save_digest, get_history
from bot.keyboards import kb_main_menu, kb_history, kb_back_menu

router = Router()

API_BASE = "http://app:8000/api/v1"

BASKET1_BTN = "📌 Basket 1 — Работа"
BASKET2_BTN = "🌍 Basket 2 — Интересы"
HISTORY_BTN = "📂 История"
PROFILE_BTN = "⚙️ Мой профиль"

MAX_ITEMS_PER_BASKET = 10  # Telegram message size guard


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_user_or_prompt(message: Message) -> dict | None:
    user = await get_tg_user(message.from_user.id)
    if not user:
        await message.answer(
            "⚠️ Профиль не найден. Пройди регистрацию: /start",
            reply_markup=kb_main_menu(),
        )
    return user


async def _get_digest(user_id: str) -> dict:
    """
    Try cached digest first. If none exists (404), run full hunt.
    This prevents re-hunting on every button press within the cache TTL.
    """
    async with httpx.AsyncClient(timeout=300) as client:
        cached = await client.get(f"{API_BASE}/digest/{user_id}")
        if cached.status_code == 200:
            return cached.json()
        # No cache — run full pipeline
        run_resp = await client.post(f"{API_BASE}/digest/run/{user_id}")
        run_resp.raise_for_status()
        digest_resp = await client.get(f"{API_BASE}/digest/{user_id}")
        digest_resp.raise_for_status()
        return digest_resp.json()


def _format_item(item: dict, idx: int) -> str:
    pub = ""
    if item.get("published_at"):
        try:
            pub = datetime.fromisoformat(item["published_at"]).strftime("%d.%m.%Y")
        except Exception:
            pub = item["published_at"][:10]

    score = int(item.get("relevance_score", 0) * 100)
    url = item.get("url", "")
    source = item.get("source", "")

    lines = [
        f"*{idx}. {item.get('title', '—')}*",
        f"{item.get('summary', '')}",
        f"📊 Релевантность: {score}%  |  📅 {pub}",
    ]
    if source:
        lines.append(f"🔗 [{source}]({url})" if url else f"📰 {source}")
    return "\n".join(lines)


def _format_digest(items: list[dict], basket_label: str) -> list[str]:
    """Split digest into Telegram-safe chunks (≤4096 chars)."""
    if not items:
        return [f"📭 В *{basket_label}* пусто — возможно, подходящих новостей сегодня нет."]

    chunks: list[str] = []
    current = f"*{basket_label}*\n\n"
    for i, item in enumerate(items[:MAX_ITEMS_PER_BASKET], 1):
        block = _format_item(item, i) + "\n\n" + "─" * 30 + "\n\n"
        if len(current) + len(block) > 4000:
            chunks.append(current)
            current = ""
        current += block
    if current:
        chunks.append(current)
    return chunks


# ── Basket handlers ───────────────────────────────────────────────────────────

async def _send_basket(message: Message, basket_key: str, basket_label: str):
    user = await _get_user_or_prompt(message)
    if not user:
        return

    wait = await message.answer("⏳ Ищу актуальные новости... Это займёт 1-2 минуты.")

    try:
        digest = await _get_digest(user["user_id"])
    except httpx.HTTPStatusError as e:
        await wait.delete()
        await message.answer(
            f"❌ Сервис временно недоступен (код {e.response.status_code}). Попробуй через минуту.",
            reply_markup=kb_main_menu(),
        )
        return
    except Exception:
        await wait.delete()
        await message.answer(
            "❌ Не удалось получить новости. Проверь соединение и попробуй снова.",
            reply_markup=kb_main_menu(),
        )
        return

    await wait.delete()

    items = digest.get(basket_key, [])
    serendipity = digest.get("serendipity", [])

    chunks = _format_digest(items, basket_label)
    for chunk in chunks:
        await message.answer(chunk, parse_mode="Markdown", disable_web_page_preview=True)

    # Serendipity bonus — only show if basket1 chosen
    if basket_key == "basket1" and serendipity:
        s = serendipity[0]
        await message.answer(
            f"✨ *Сюрприз дня:*\n\n{_format_item(s, 1)}",
            parse_mode="Markdown",
            disable_web_page_preview=True,
        )

    # Save to history
    payload = {"items": items, "label": basket_label, "fetched_count": digest.get("fetched_count", 0)}
    await save_digest(message.from_user.id, basket_key, payload)

    filtered = digest.get("filtered_count", 0)
    fetched = digest.get("fetched_count", 0)
    if items:
        footer = f"✅ Показано *{len(items)}* из *{fetched}* найденных. Шума отфильтровано: *{filtered}*."
    else:
        footer = f"📭 По твоему профилю сегодня подходящих статей не нашлось.\nВсего проверено: *{fetched}*, отфильтровано как шум: *{filtered}*."
    await message.answer(footer, parse_mode="Markdown", reply_markup=kb_main_menu())


@router.message(F.text == BASKET1_BTN)
async def basket1(message: Message):
    await _send_basket(message, "basket1", "📌 Basket 1 — Профессиональное")


@router.message(F.text == BASKET2_BTN)
async def basket2(message: Message):
    await _send_basket(message, "basket2", "🌍 Basket 2 — Интересы")


# ── History ───────────────────────────────────────────────────────────────────

@router.message(F.text == HISTORY_BTN)
async def show_history(message: Message):
    user = await _get_user_or_prompt(message)
    if not user:
        return

    entries = await get_history(message.from_user.id, limit=7)
    if not entries:
        await message.answer(
            "📭 История пуста. Сначала запроси подборку через Basket 1 или Basket 2.",
            reply_markup=kb_main_menu(),
        )
        return

    await message.answer(
        "📂 *История подборок* (последние 7):\nВыбери запись:",
        parse_mode="Markdown",
        reply_markup=kb_history(entries),
    )


@router.callback_query(F.data.startswith("history:"))
async def show_history_entry(callback: CallbackQuery):
    entry_id = int(callback.data.split(":")[1])
    entries = await get_history(callback.from_user.id, limit=7)
    entry = next((e for e in entries if e["id"] == entry_id), None)

    if not entry:
        await callback.answer("Запись не найдена", show_alert=True)
        return

    basket_label = "📌 Basket 1" if entry["basket"] == "basket1" else "🌍 Basket 2"
    items = entry["payload"].get("items", [])
    dt = datetime.fromisoformat(entry["created_at"]).strftime("%d.%m.%Y %H:%M")

    chunks = _format_digest(items, f"{basket_label} — {dt}")
    for chunk in chunks:
        await callback.message.answer(
            chunk, parse_mode="Markdown",
            disable_web_page_preview=True,
            reply_markup=kb_back_menu(),
        )
    await callback.answer()


@router.callback_query(F.data == "back_menu")
async def back_to_menu(callback: CallbackQuery):
    await callback.message.answer("Главное меню:", reply_markup=kb_main_menu())
    await callback.answer()


# ── Profile info ──────────────────────────────────────────────────────────────

@router.message(F.text == PROFILE_BTN)
async def show_profile(message: Message):
    user = await _get_user_or_prompt(message)
    if not user:
        return

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{API_BASE}/profile/{user['user_id']}")
            resp.raise_for_status()
            p = resp.json()
    except Exception:
        await message.answer("❌ Не удалось загрузить профиль.", reply_markup=kb_main_menu())
        return

    text = (
        f"⚙️ *Твой профиль*\n\n"
        f"👤 Имя: {p.get('name', '—')}\n"
        f"🌍 Страна: {p.get('country', '—')}\n"
        f"🗣 Языки: {', '.join(p.get('language', []))}\n\n"
        f"💼 Роль: {p.get('role', '—')}\n"
        f"🏭 Область: {p.get('field', '—')}\n\n"
        f"📌 *Basket 1:* {', '.join(p.get('professional_topics', [])) or '—'}\n"
        f"🌍 *Basket 2:* {', '.join(p.get('interest_topics', [])) or '—'}\n"
        f"🎯 Хобби: {', '.join(p.get('hobbies', [])) or '—'}\n"
        f"🚫 Блок: {', '.join(p.get('block_topics', [])) or '—'}\n"
    )
    await message.answer(text, parse_mode="Markdown", reply_markup=kb_main_menu())
