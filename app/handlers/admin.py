import asyncio
import csv
import io
import logging
from html import escape
from secrets import token_hex

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import texts
from app.database import LEAD_FIELDS, Database
from app.keyboards import admin_keyboard, keyboard
from app.screens import current_screen, edit_screen
from app.states import BroadcastForm
from config import Settings


router = Router()
logger = logging.getLogger(__name__)
BACK = (texts.BACK_ADMIN, "admin:panel")
BROADCAST_LIMIT = 1800


async def is_admin(event: Message | CallbackQuery, settings: Settings) -> bool:
    return event.from_user is not None and event.from_user.id in settings.admins


router.message.filter(F.chat.type == ChatType.PRIVATE, is_admin)
router.callback_query.filter(
    F.message.chat.type == ChatType.PRIVATE,
    F.message.func(lambda msg: isinstance(msg, Message)),
    is_admin,
)


@router.message(Command("admin"))
async def panel_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.ADMIN_PANEL, reply_markup=admin_keyboard())


@router.message(Command("stats"))
async def stats_command(message: Message, db: Database, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.STATS.format(**await db.get_stats()), reply_markup=keyboard(BACK))


@router.callback_query(F.data == "admin:panel")
async def panel(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await state.clear()
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.ADMIN_PANEL, admin_keyboard(),
    )


@router.callback_query(F.data == "admin:stats")
async def stats(callback: CallbackQuery, db: Database, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await state.clear()
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.STATS.format(**await db.get_stats()), keyboard(BACK),
    )


def compact(value: str, limit: int) -> str:
    line = " ".join(value.split())
    return escape(line if len(line) <= limit else f"{line[:limit - 1]}…")


@router.callback_query(F.data == "admin:recent")
async def recent(callback: CallbackQuery, db: Database, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await state.clear()
    entries = [
        texts.RECENT_LEAD.format(
            id=row["id"], lead_type=texts.LEAD_TYPES[row["lead_type"]],
            created_at=escape(row["created_at"]),
            telegram=escape(f"@{row['username']}" if row["username"] else str(row["user_id"])),
            contact=compact(row["contact"], 65), details=compact(row["details"], 65),
        )
        for row in await db.get_recent_leads()
    ]
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.RECENT_TITLE + "\n\n" + "\n\n".join(entries or [texts.NO_LEADS]), keyboard(BACK),
    )


def csv_value(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


@router.callback_query(F.data == "admin:csv")
async def export_csv(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    await callback.answer()
    await state.clear()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(LEAD_FIELDS)
    for row in await db.get_all_leads():
        writer.writerow(csv_value(row[column]) for column in LEAD_FIELDS)
    document = BufferedInputFile(output.getvalue().encode("utf-8-sig"), texts.CSV_FILENAME)
    await callback.message.answer_document(document, protect_content=True)


@router.callback_query(F.data == "admin:broadcast")
async def broadcast_start(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    screen_id = await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.ASK_BROADCAST, keyboard(BACK),
    )
    await state.set_data({"screen_id": screen_id})
    await state.set_state(BroadcastForm.text)


@router.message(BroadcastForm.text, F.text, ~F.text.startswith("/"))
@router.message(BroadcastForm.text, ~F.text)
async def broadcast_preview(message: Message, state: FSMContext, bot: Bot) -> None:
    body = (message.text or "").strip()
    if not body or len(body) > BROADCAST_LIMIT:
        await message.answer(texts.BROADCAST_INVALID.format(limit=BROADCAST_LIMIT))
        return
    data = await state.get_data()
    confirmation = f"admin:send:{token_hex(8)}"
    screen_id = await edit_screen(
        bot, message.chat.id, data["screen_id"], texts.BROADCAST_PREVIEW.format(body=escape(body)),
        keyboard((texts.SEND_BROADCAST, confirmation), BACK),
    )
    await state.update_data(screen_id=screen_id, body=body, confirmation=confirmation)
    await state.set_state(BroadcastForm.confirm)


async def send_broadcast(bot: Bot, user_id: int, body: str) -> bool:
    try:
        try:
            await bot.send_message(user_id, body)
        except TelegramRetryAfter as error:
            await asyncio.sleep(error.retry_after + 1)
            await bot.send_message(user_id, body)
    except TelegramAPIError as error:
        logger.warning("Broadcast to %s failed (%s)", user_id, type(error).__name__)
        return False
    return True


@router.callback_query(BroadcastForm.confirm, F.data.startswith("admin:send:"))
async def broadcast_confirm(
    callback: CallbackQuery, state: FSMContext, db: Database, bot: Bot,
) -> None:
    data = await state.get_data()
    if callback.data != data.get("confirmation") or not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    chat_id = callback.message.chat.id
    recipients = await db.get_all_user_ids()
    screen_id = await edit_screen(
        bot, chat_id, callback.message.message_id, texts.BROADCAST_RUNNING,
    )
    await state.clear()
    sent = 0
    body = escape(data["body"])
    for user_id in recipients:
        sent += await send_broadcast(bot, user_id, body)
        await asyncio.sleep(0.05)
    await edit_screen(
        bot, chat_id, screen_id,
        texts.BROADCAST_REPORT.format(total=len(recipients), sent=sent, failed=len(recipients) - sent),
        admin_keyboard(),
    )
