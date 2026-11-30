from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import texts
from app.database import Database
from app.keyboards import keyboard, main_keyboard
from app.schedule import utc_timestamp
from app.screens import current_screen, edit_screen, reset_form, show_form
from app.services.contacts import valid_contact
from app.services.notifier import notify_lead
from app.states import LeadForm
from config import Settings

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(
    F.message.func(lambda msg: isinstance(msg, Message)), F.message.chat.type == ChatType.PRIVATE,
)
LEAD_NAVIGATION = ((texts.LEAD_BACK, "lead:back"), (texts.LEAD_CANCEL, "lead:cancel"))


def intro_keyboard(developer_link: str | None) -> InlineKeyboardMarkup:
    buttons = keyboard((texts.LEAD_FORM, "lead:form"), (texts.LEAD_BACK_MENU, "menu"))
    developer = InlineKeyboardButton(text=texts.LEAD_DEVELOPER, url=developer_link) if developer_link else (
        InlineKeyboardButton(text=texts.LEAD_DEVELOPER, callback_data="lead:developer")
    )
    buttons.inline_keyboard.insert(0, [developer])
    return buttons


async def show_intro(message: Message, state: FSMContext, bot: Bot, settings: Settings) -> None:
    developer_link = settings.developer_link
    try:
        await show_form(
            message, bot, state, LeadForm.intro, texts.LEAD_INTRO, intro_keyboard(developer_link),
        )
    except TelegramBadRequest as error:
        reason = error.message.lower()
        if not developer_link or not developer_link.startswith("tg://") or not any(
            code in reason for code in ("button_user_privacy_restricted", "button_user_invalid", "user not found")
        ):
            raise
        await show_form(message, bot, state, LeadForm.intro, texts.LEAD_INTRO, intro_keyboard(None))


async def show_contact(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.set_data({"screen_id": message.message_id})
    await show_form(
        message, bot, state, LeadForm.contact, texts.ASK_CONTACT,
        keyboard((texts.LEAD_SHARE_TELEGRAM, "lead:telegram"), *LEAD_NAVIGATION),
    )


@router.callback_query(F.data == "lead")
async def start(callback: CallbackQuery, state: FSMContext, bot: Bot, settings: Settings) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    await show_intro(callback.message, state, bot, settings)


@router.callback_query(LeadForm.intro, F.data == "lead:developer")
async def developer_unavailable(callback: CallbackQuery, state: FSMContext) -> None:
    if await current_screen(callback, state):
        await callback.answer(texts.LEAD_DEVELOPER_UNAVAILABLE, show_alert=True)
    else:
        await callback.answer(texts.EXPIRED_BUTTON)


@router.callback_query(LeadForm.intro, F.data == "lead:form")
async def begin_form(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await show_contact(callback.message, state, bot)


@router.callback_query(LeadForm.contact, F.data == "lead:back")
@router.callback_query(LeadForm.niche, F.data == "lead:back")
async def back(callback: CallbackQuery, state: FSMContext, bot: Bot, settings: Settings) -> None:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    if await state.get_state() == LeadForm.niche.state:
        await show_contact(callback.message, state, bot)
    else:
        await state.clear()
        await show_intro(callback.message, state, bot, settings)


@router.callback_query(LeadForm.contact, F.data == "lead:cancel")
@router.callback_query(LeadForm.niche, F.data == "lead:cancel")
async def cancel(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await state.clear()
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, texts.WELCOME, main_keyboard(),
    )


async def ask_niche(message: Message, state: FSMContext, bot: Bot, contact: str) -> None:
    await show_form(
        message, bot, state, LeadForm.niche, texts.ASK_NICHE, keyboard(*LEAD_NAVIGATION),
        contact=contact, consent_at=utc_timestamp(),
    )


@router.callback_query(LeadForm.contact, F.data == "lead:telegram")
async def share_telegram(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    user = callback.from_user
    contact = f"@{user.username}" if user.username else f"tg://user?id={user.id}"
    await ask_niche(callback.message, state, bot, contact)


@router.message(LeadForm.contact)
async def enter_contact(message: Message, state: FSMContext, bot: Bot) -> None:
    contact = valid_contact((message.text or "").strip())
    if contact is None:
        await message.answer(texts.CONTACT_INVALID)
        return
    await ask_niche(message, state, bot, contact)


@router.message(LeadForm.niche)
async def submit(
    message: Message, state: FSMContext, db: Database, bot: Bot, settings: Settings,
) -> None:
    niche = " ".join((message.text or "").split())
    if not 2 <= len(niche) <= 500:
        await message.answer(texts.NICHE_INVALID)
        return
    data = await state.get_data()
    user = message.from_user
    lead_id = await db.save_lead(user.id, user.username, niche, data["contact"], data["consent_at"])
    await state.clear()
    try:
        await edit_screen(bot, message.chat.id, data["screen_id"], texts.LEAD_SAVED, main_keyboard())
    finally:
        status = await notify_lead(
            settings, lead_id, user.id, user.username, niche, data["contact"], data["consent_at"],
        )
        await db.set_lead_notification(lead_id, status)
