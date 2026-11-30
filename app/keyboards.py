from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import texts


def keyboard(*buttons: tuple[str, str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=callback)]
        for label, callback in buttons
    ])


def main_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = [(texts.NEW_LEAD, "lead:client"), (texts.DEV_DEMO, "lead:dev_demo")]
    if is_admin:
        buttons.append((texts.ADMIN_PANEL, "admin:panel"))
    return keyboard(*buttons)


def admin_keyboard() -> InlineKeyboardMarkup:
    return keyboard(
        (texts.STATS_BUTTON, "admin:stats"),
        (texts.RECENT_BUTTON, "admin:recent"),
        (texts.CSV_BUTTON, "admin:csv"),
        (texts.BROADCAST_BUTTON, "admin:broadcast"),
        (texts.BACK_MENU, "menu"),
    )
