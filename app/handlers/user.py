from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from app.database import Database
from app.keyboards import BACK_MENU, keyboard, main_keyboard
from app.screens import edit_screen

router = Router()
fallback_router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(F.message.func(lambda msg: isinstance(msg, Message)))
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
fallback_router.message.filter(F.chat.type == ChatType.PRIVATE)


@router.message(CommandStart())
async def start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.WELCOME, reply_markup=main_keyboard())


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.CANCELLED, reply_markup=main_keyboard())


@router.callback_query(F.data == "menu")
async def menu(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await state.clear()
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, texts.WELCOME, main_keyboard(),
    )


@router.callback_query(F.data == "studio")
async def studio(callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    await callback.answer()
    await state.clear()
    lines = [
        texts.SERVICE_LINE.format(
            name=escape(row["name"]), duration_min=row["duration_min"], price=row["price"],
        )
        for row in await db.services()
    ]
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        "\n".join([texts.STUDIO_INFO, *lines]), keyboard(BACK_MENU),
    )


@fallback_router.message()
async def fallback(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await message.answer(texts.USE_BUTTONS)
    else:
        await message.answer(texts.UNKNOWN_MESSAGE, reply_markup=main_keyboard())


@fallback_router.callback_query()
async def stale_callback(callback: CallbackQuery) -> None:
    await callback.answer(texts.EXPIRED_BUTTON)
