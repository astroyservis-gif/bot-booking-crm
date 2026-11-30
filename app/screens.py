from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReplyKeyboardRemove

import texts
from app.states import BookingForm


async def edit_screen(
    bot: Bot, chat_id: int, message_id: int, text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> int:
    try:
        await bot.edit_message_text(
            chat_id=chat_id, message_id=message_id, text=text, reply_markup=reply_markup,
        )
    except TelegramBadRequest as error:
        reason = error.message.lower()
        if "message is not modified" in reason:
            return message_id
        if "message to edit not found" not in reason and "message can't be edited" not in reason:
            raise
        message = await bot.send_message(chat_id, text, reply_markup=reply_markup)
        return message.message_id
    return message_id


async def current_screen(callback: CallbackQuery, state: FSMContext) -> bool:
    data = await state.get_data()
    return (
        isinstance(callback.message, Message)
        and callback.message.message_id == data.get("screen_id")
    )


async def close_phone_prompt(message: Message, prompt_id: int, notice: str) -> None:
    await message.answer(notice, reply_markup=ReplyKeyboardRemove())
    try:
        await message.bot.delete_message(chat_id=message.chat.id, message_id=prompt_id)
    except TelegramBadRequest as error:
        reason = error.message.lower()
        if "message to delete not found" not in reason and "message can't be deleted" not in reason:
            raise


async def reset_form(message: Message, state: FSMContext) -> bool:
    waiting_for_phone = await state.get_state() == BookingForm.phone.state
    data = await state.get_data() if waiting_for_phone else {}
    await state.clear()
    if waiting_for_phone:
        await close_phone_prompt(message, data["screen_id"], texts.CANCELLED)
    return waiting_for_phone


async def show_form(
    message: Message, bot: Bot, state: FSMContext, next_state,
    body: str, markup: InlineKeyboardMarkup, **data,
) -> None:
    saved = await state.get_data()
    screen_id = await edit_screen(
        bot, message.chat.id, saved.get("screen_id", message.message_id), body, markup,
    )
    await state.update_data(screen_id=screen_id, **data)
    await state.set_state(next_state)
