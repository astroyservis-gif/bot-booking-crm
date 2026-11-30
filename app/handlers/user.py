from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from app.database import Database
from app.keyboards import main_keyboard
from app.screens import edit_screen
from config import Settings


router = Router()
fallback_router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE, F.from_user)
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
fallback_router.message.filter(F.chat.type == ChatType.PRIVATE)


@router.message(CommandStart())
async def start(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    await db.save_user(message.from_user.id, message.from_user.full_name)
    await message.answer(
        texts.WELCOME, reply_markup=main_keyboard(message.from_user.id in settings.admins)
    )


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await message.answer(
        texts.CANCELLED, reply_markup=main_keyboard(message.from_user.id in settings.admins)
    )


@router.callback_query(F.data == "menu", F.message.func(lambda msg: isinstance(msg, Message)))
async def menu(callback: CallbackQuery, state: FSMContext, bot: Bot, settings: Settings) -> None:
    await callback.answer()
    await state.clear()
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, texts.WELCOME,
        main_keyboard(callback.from_user.id in settings.admins),
    )


@router.message(Command("admin", "stats"))
async def denied(message: Message) -> None:
    await message.answer(texts.ACCESS_DENIED)


@fallback_router.message(StateFilter(None), F.text, F.from_user)
async def fallback(message: Message, settings: Settings) -> None:
    await message.answer(
        texts.UNKNOWN_MESSAGE, reply_markup=main_keyboard(message.from_user.id in settings.admins)
    )


@fallback_router.callback_query()
async def stale_callback(callback: CallbackQuery, settings: Settings) -> None:
    answer = texts.EXPIRED_BUTTON
    if (
        callback.data and callback.data.startswith("admin:")
        and callback.from_user.id not in settings.admins
    ):
        answer = texts.ACCESS_DENIED
    await callback.answer(answer)
