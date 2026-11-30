from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message


async def edit_screen(
    bot: Bot, chat_id: int, message_id: int, text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> int:
    try:
        await bot.edit_message_text(
            chat_id=chat_id, message_id=message_id, text=text, reply_markup=reply_markup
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
