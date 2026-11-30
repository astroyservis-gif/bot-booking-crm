from typing import Annotated

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from pydantic import Field

import texts

CallbackNumber = Annotated[int, Field(ge=0, le=2**63 - 1)]
Button = tuple[str, str]
BACK_MENU = (texts.BACK_MENU, "menu")


class BookingChoice(CallbackData, prefix="b"):
    action: str
    value: CallbackNumber = 0


class ClientAction(CallbackData, prefix="visit"):
    action: str
    booking_id: CallbackNumber
    page: CallbackNumber = 0


class OwnerAction(CallbackData, prefix="crm"):
    action: str
    value: CallbackNumber = 0
    page: CallbackNumber = 0


def button(label: str, data: str | CallbackData) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=label, callback_data=data if isinstance(data, str) else data.pack(),
    )


def keyboard(*buttons: Button) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[button(label, data)] for label, data in buttons])


def grid_keyboard(choices: list[Button], *footer: Button, width: int = 3) -> InlineKeyboardMarkup:
    buttons = [button(label, data) for label, data in choices]
    rows = [buttons[index:index + width] for index in range(0, len(buttons), width)]
    return InlineKeyboardMarkup(
        inline_keyboard=rows + [[button(label, data)] for label, data in footer],
    )


def main_keyboard() -> InlineKeyboardMarkup:
    return keyboard(
        (texts.BOOK, "book"),
        (texts.MY_BOOKINGS, "my"),
        (texts.STUDIO, "studio"),
        (texts.OWNER, "owner"),
        (texts.AGENCY, "lead"),
    )


def phone_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=texts.SHARE_PHONE, request_contact=True)],
            [KeyboardButton(text=texts.CANCEL_PHONE)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
