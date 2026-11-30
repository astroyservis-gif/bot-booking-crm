from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import texts
from app.database import Database
from app.handlers.booking import service_keyboard
from app.handlers.visits import my_bookings_screen
from app.keyboards import BACK_MENU, keyboard, main_keyboard
from app.screens import edit_screen, reset_form
from app.states import BookingForm

router = Router()
fallback_router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(F.message.func(lambda msg: isinstance(msg, Message)))
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)
fallback_router.message.filter(F.chat.type == ChatType.PRIVATE)


@router.message(CommandStart())
async def start(message: Message, state: FSMContext) -> None:
    await reset_form(message, state)
    await message.answer(texts.WELCOME, reply_markup=main_keyboard())


@router.message(Command("book"))
async def book(message: Message, state: FSMContext, db: Database) -> None:
    await reset_form(message, state)
    screen = await message.answer(texts.CHOOSE_SERVICE, reply_markup=await service_keyboard(db))
    await state.update_data(screen_id=screen.message_id)
    await state.set_state(BookingForm.service)


@router.message(Command("my"))
async def my_bookings(message: Message, state: FSMContext, db: Database) -> None:
    await reset_form(message, state)
    body, markup = await my_bookings_screen(db, message.from_user.id)
    await message.answer(body, reply_markup=markup)


@router.message(Command("cancel"))
@router.message(BookingForm.phone, F.text == texts.CANCEL_PHONE)
async def cancel(message: Message, state: FSMContext) -> None:
    interrupted_phone = await reset_form(message, state)
    await message.answer(texts.WELCOME if interrupted_phone else texts.CANCELLED, reply_markup=main_keyboard())


@router.callback_query(F.data == "menu")
async def menu(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, texts.WELCOME, main_keyboard(),
    )


@router.callback_query(F.data == "studio")
async def studio(callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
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
