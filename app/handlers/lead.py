from datetime import datetime, timezone
from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from app.database import Database, LeadType
from app.keyboards import keyboard, main_keyboard
from app.screens import current_screen, edit_screen
from app.services.notifier import notify_lead
from app.states import LeadForm
from config import Settings


router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE, F.from_user)
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
DETAILS_LIMIT = 1200
CONTACT_LIMIT = 160
BACK = (texts.BACK_MENU, "menu")


def consent_text() -> str:
    return texts.CONSENT.format(
        operator=escape(texts.OPERATOR_NAME), withdrawal=escape(texts.CONSENT_WITHDRAWAL)
    )


@router.callback_query(
    F.data.in_({"lead:client", "lead:dev_demo"}),
    F.message.func(lambda msg: isinstance(msg, Message)),
)
async def start(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    screen_id = await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, texts.ASK_DETAILS,
        keyboard(BACK),
    )
    await state.set_data({"lead_type": callback.data.split(":")[1], "screen_id": screen_id})
    await state.set_state(LeadForm.details)


@router.message(LeadForm.details)
async def details(message: Message, state: FSMContext, bot: Bot) -> None:
    value = (message.text or "").strip()
    if not value or len(value) > DETAILS_LIMIT:
        await message.answer(texts.DETAILS_INVALID.format(limit=DETAILS_LIMIT))
        return
    data = await state.get_data()
    screen_id = await edit_screen(
        bot, message.chat.id, data["screen_id"],
        texts.ASK_CONSENT.format(consent=consent_text()),
        keyboard((texts.SHARE_TELEGRAM, "lead:telegram"), (texts.ENTER_CONTACT, "lead:manual"), BACK),
    )
    await state.update_data(details=value, screen_id=screen_id)
    await state.set_state(LeadForm.consent)


@router.callback_query(LeadForm.consent, F.data == "lead:manual")
@router.callback_query(LeadForm.confirm_contact, F.data == "lead:change")
async def ask_contact(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    screen_id = await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.ASK_MANUAL, keyboard(BACK),
    )
    await state.update_data(screen_id=screen_id, contact=None)
    await state.set_state(LeadForm.manual_contact)


@router.message(LeadForm.manual_contact)
async def preview_contact(message: Message, state: FSMContext, bot: Bot) -> None:
    contact = (message.text or "").strip()
    if not contact or len(contact) > CONTACT_LIMIT:
        await message.answer(texts.MANUAL_INVALID.format(limit=CONTACT_LIMIT))
        return
    data = await state.get_data()
    screen_id = await edit_screen(
        bot, message.chat.id, data["screen_id"],
        texts.CONTACT_PREVIEW.format(consent=consent_text(), contact=escape(contact)),
        keyboard((texts.SEND_CONTACT, "lead:send"), (texts.CHANGE_CONTACT, "lead:change"), BACK),
    )
    await state.update_data(contact=contact, screen_id=screen_id)
    await state.set_state(LeadForm.confirm_contact)


@router.message(StateFilter(LeadForm.consent, LeadForm.confirm_contact))
async def remind_buttons(message: Message) -> None:
    await message.answer(texts.USE_LEAD_BUTTONS)


@router.callback_query(LeadForm.consent, F.data == "lead:telegram")
@router.callback_query(LeadForm.confirm_contact, F.data == "lead:send")
async def submit(
    callback: CallbackQuery, state: FSMContext, db: Database, bot: Bot, settings: Settings,
) -> None:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    data = await state.get_data()
    user = callback.from_user
    if callback.data == "lead:telegram":
        contact = f"@{user.username}" if user.username else f"tg://user?id={user.id}"
    else:
        contact = data["contact"]
    lead_type: LeadType = data["lead_type"]
    consent_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    await db.save_user(user.id, user.full_name)
    lead_id = await db.save_lead(user.id, user.username, lead_type, data["details"], contact, consent_at)
    await state.clear()
    try:
        await edit_screen(
            bot, callback.message.chat.id, callback.message.message_id, texts.LEAD_SAVED,
            main_keyboard(user.id in settings.admins),
        )
    finally:
        await notify_lead(
            bot, settings, lead_id, user.id, user.username, lead_type,
            data["details"], contact, consent_at,
        )
