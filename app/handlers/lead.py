from html import escape
from uuid import uuid4

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from app.database import Database
from app.keyboards import BACK_MENU, keyboard, main_keyboard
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


@router.callback_query(F.data == "lead")
async def start(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    await show_form(callback.message, bot, state, LeadForm.niche, texts.ASK_NICHE, keyboard(BACK_MENU))


@router.message(LeadForm.niche)
async def niche(message: Message, state: FSMContext, bot: Bot) -> None:
    value = " ".join((message.text or "").split())
    if not 2 <= len(value) <= 500:
        await message.answer(texts.NICHE_INVALID)
        return
    await show_form(
        message, bot, state, LeadForm.consent, texts.LEAD_CONSENT,
        keyboard((texts.ALLOW_INPUT, "lead:consent"), BACK_MENU), niche=value,
    )


@router.callback_query(LeadForm.consent, F.data == "lead:consent")
async def consent(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await show_form(callback.message, bot, state, LeadForm.contact, texts.ASK_CONTACT, keyboard(BACK_MENU))


@router.message(LeadForm.contact)
async def contact(message: Message, state: FSMContext, bot: Bot) -> None:
    value = valid_contact((message.text or "").strip())
    if value is None:
        await message.answer(texts.CONTACT_INVALID)
        return
    data = await state.get_data()
    confirm = f"lead:save:{uuid4().hex}"
    body = texts.LEAD_PREVIEW.format(
        niche=escape(data["niche"]), contact=escape(value), consent=texts.LEAD_CONSENT,
    )
    await show_form(
        message, bot, state, LeadForm.confirm, body,
        keyboard((texts.SUBMIT_LEAD, confirm), BACK_MENU), contact=value, confirm=confirm,
    )


@router.callback_query(LeadForm.confirm, F.data.startswith("lead:save:"))
async def submit(
    callback: CallbackQuery, state: FSMContext, db: Database, bot: Bot, settings: Settings,
) -> None:
    data = await state.get_data()
    if not await current_screen(callback, state) or callback.data != data.get("confirm"):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    user = callback.from_user
    consent_at = utc_timestamp()
    lead_id = await db.save_lead(user.id, user.username, data["niche"], data["contact"], consent_at)
    await state.clear()
    try:
        await edit_screen(
            bot, callback.message.chat.id, callback.message.message_id, texts.LEAD_SAVED, main_keyboard(),
        )
    finally:
        status = await notify_lead(settings, lead_id, user.id, user.username, data["niche"], data["contact"], consent_at)
        await db.set_lead_notification(lead_id, status)
