"""
/start handler + full onboarding FSM.
Collects UserProfile fields step by step, then registers via FastAPI.
"""
import httpx
from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery

from bot.states import Onboarding
from bot.keyboards import kb_start, kb_main_menu, kb_skip, kb_confirm
from bot.db import save_tg_user, get_tg_user

router = Router()

API_BASE = "http://app:8000/api/v1"

SKIP = "⏭ Пропустить"

# ── Questions ────────────────────────────────────────────────────────────────

QUESTIONS = {
    "name":                "👋 Привет! Как тебя зовут?",
    "country":             "🌍 В какой стране ты находишься? (например: KZ, RU, US)",
    "language":            "🗣 На каких языках читать новости?\n(через запятую: ru, en)",
    "role":                "💼 Кто ты по роли?\n(например: SOC Analyst, Cybersecurity Engineer, CISO)",
    "field":               "🏭 В какой области работаешь?\n(например: Information Security, FinTech, Healthcare)",
    "professional_topics": (
        "📌 Basket 1 — темы которые нельзя пропустить на работе:\n"
        "Введи ключевые слова через запятую\n"
        "(например: CVE, ransomware, zero-day, threat intelligence)"
    ),
    "interest_topics":     (
        "🌍 Basket 2 — интересы за пределами работы:\n"
        "Введи через запятую (или пропусти)\n"
        "(например: AI, geopolitics, fintech)"
    ),
    "hobbies":             (
        "🎯 Хобби? Это помогает находить неожиданные инсайты\n"
        "(например: chess, hiking — или пропусти)"
    ),
    "block_topics":        (
        "🚫 Что всегда фильтровать? Эти темы никогда не попадут в подборку\n"
        "(например: celebrity, sports scores — или пропусти)"
    ),
}


def _parse_list(text: str) -> list[str]:
    if not text or text == SKIP:
        return []
    return [x.strip() for x in text.replace(";", ",").split(",") if x.strip()]


def _profile_summary(data: dict) -> str:
    return (
        f"📋 *Твой профиль:*\n\n"
        f"👤 Имя: {data.get('name', '—')}\n"
        f"🌍 Страна: {data.get('country', '—')}\n"
        f"🗣 Языки: {', '.join(data.get('language', []))}\n\n"
        f"💼 Роль: {data.get('role', '—')}\n"
        f"🏭 Область: {data.get('field', '—')}\n\n"
        f"📌 *Basket 1:* {', '.join(data.get('professional_topics', [])) or '—'}\n"
        f"🌍 *Basket 2:* {', '.join(data.get('interest_topics', [])) or '—'}\n"
        f"🎯 Хобби: {', '.join(data.get('hobbies', [])) or '—'}\n"
        f"🚫 Блок: {', '.join(data.get('block_topics', [])) or '—'}\n"
    )


# ── /start ────────────────────────────────────────────────────────────────────

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    user = await get_tg_user(message.from_user.id)
    if user:
        await message.answer(
            f"С возвращением, {user['name']}! 👋\nВыбери что показать:",
            reply_markup=kb_main_menu(),
        )
        return

    await message.answer(
        "👋 Добро пожаловать в *SanityShield* — твой когнитивный иммунитет от информационного шума.\n\n"
        "Я помогу собрать персонализированную подборку новостей под твой профиль.\n"
        "Займёт около 2 минут.",
        parse_mode="Markdown",
        reply_markup=kb_start(),
    )


@router.message(F.text == "🚀 Начать")
async def btn_start(message: Message, state: FSMContext):
    await state.set_state(Onboarding.name)
    await message.answer(QUESTIONS["name"])


# ── Onboarding steps ─────────────────────────────────────────────────────────

@router.message(Onboarding.name)
async def step_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(Onboarding.country)
    await message.answer(QUESTIONS["country"])


@router.message(Onboarding.country)
async def step_country(message: Message, state: FSMContext):
    await state.update_data(country=message.text.strip().upper())
    await state.set_state(Onboarding.language)
    await message.answer(QUESTIONS["language"], reply_markup=kb_skip())


@router.message(Onboarding.language)
async def step_language(message: Message, state: FSMContext):
    langs = _parse_list(message.text) or ["en"]
    await state.update_data(language=langs)
    await state.set_state(Onboarding.role)
    await message.answer(QUESTIONS["role"])


@router.message(Onboarding.role)
async def step_role(message: Message, state: FSMContext):
    await state.update_data(role=message.text.strip())
    await state.set_state(Onboarding.field)
    await message.answer(QUESTIONS["field"])


@router.message(Onboarding.field)
async def step_field(message: Message, state: FSMContext):
    await state.update_data(field=message.text.strip())
    await state.set_state(Onboarding.professional_topics)
    await message.answer(QUESTIONS["professional_topics"])


@router.message(Onboarding.professional_topics)
async def step_professional(message: Message, state: FSMContext):
    await state.update_data(professional_topics=_parse_list(message.text))
    await state.set_state(Onboarding.interest_topics)
    await message.answer(QUESTIONS["interest_topics"], reply_markup=kb_skip())


@router.message(Onboarding.interest_topics)
async def step_interests(message: Message, state: FSMContext):
    await state.update_data(interest_topics=_parse_list(message.text))
    await state.set_state(Onboarding.hobbies)
    await message.answer(QUESTIONS["hobbies"], reply_markup=kb_skip())


@router.message(Onboarding.hobbies)
async def step_hobbies(message: Message, state: FSMContext):
    await state.update_data(hobbies=_parse_list(message.text))
    await state.set_state(Onboarding.block_topics)
    await message.answer(QUESTIONS["block_topics"], reply_markup=kb_skip())


@router.message(Onboarding.block_topics)
async def step_block(message: Message, state: FSMContext):
    await state.update_data(block_topics=_parse_list(message.text))
    await state.set_state(Onboarding.confirm)

    data = await state.get_data()
    await message.answer(
        _profile_summary(data) + "\n\nВсё верно?",
        parse_mode="Markdown",
        reply_markup=kb_confirm(),
    )


# ── Confirm ───────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "profile_confirm", Onboarding.confirm)
async def confirm_profile(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.clear()

    tg = callback.from_user
    profile_payload = {
        "name": data.get("name", tg.first_name or ""),
        "email": "",
        "country": data.get("country", "Global"),
        "language": data.get("language", ["en"]),
        "role": data.get("role", "cybersecurity_specialist"),
        "field": data.get("field", "Information Security"),
        "professional_topics": data.get("professional_topics", []),
        "interest_topics": data.get("interest_topics", []),
        "hobbies": data.get("hobbies", []),
        "block_topics": data.get("block_topics", []),
        "entity_whitelist": [],
        "sensationalism_filter": 6,
        "digest_frequency": "daily",
        "w1": 0.50,
        "w2": 0.30,
        "w3": 0.20,
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{API_BASE}/profile/register", json=profile_payload)
            resp.raise_for_status()
            saved = resp.json()
            user_id = saved["user_id"]
    except Exception as e:
        await callback.message.answer(
            "❌ Ошибка сохранения профиля. Попробуй ещё раз: /start"
        )
        return

    await save_tg_user(tg.id, user_id, data.get("name", tg.first_name or ""))

    await callback.message.edit_text(
        f"✅ Профиль сохранён!\n\n"
        f"Теперь выбери подборку:\n"
        f"• *Basket 1* — критически важные рабочие новости\n"
        f"• *Basket 2* — интересное из мира",
        parse_mode="Markdown",
    )
    await callback.message.answer("Главное меню:", reply_markup=kb_main_menu())
    await callback.answer()


@router.callback_query(F.data == "profile_edit", Onboarding.confirm)
async def edit_profile(callback: CallbackQuery, state: FSMContext):
    await state.set_state(Onboarding.name)
    await callback.message.answer(
        "Хорошо, начнём заново. " + QUESTIONS["name"]
    )
    await callback.answer()
