from datetime import date

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

import texts
from app.database import Database
from app.handlers.booking import booking_text
from app.keyboards import BACK_MENU, ClientAction, keyboard
from app.schedule import clock_label, studio_now, time_has_passed
from app.screens import edit_screen, reset_form

router = Router()
router.callback_query.filter(
    F.message.func(lambda msg: isinstance(msg, Message)), F.message.chat.type == ChatType.PRIVATE,
)
PAGE_SIZE = 8
BACK_LIST = (texts.MY_BOOKINGS, "my")


async def my_bookings_screen(
    db: Database, user_id: int, page: int = 0,
) -> tuple[str, InlineKeyboardMarkup]:
    rows = await db.client_bookings(user_id)
    page = min(page, max(0, (len(rows) - 1) // PAGE_SIZE))
    start = page * PAGE_SIZE
    buttons = [
        (texts.BOOKING_CHOICE.format(
            id=row["id"], day=date.fromisoformat(row["visit_date"]).strftime("%d.%m"),
            time=clock_label(row["start_min"]), service=row["service"],
        ), ClientAction(action="open", booking_id=row["id"]).pack())
        for row in rows[start:start + PAGE_SIZE]
    ]
    if page:
        buttons.append((texts.PREV, ClientAction(action="page", booking_id=0, page=page - 1).pack()))
    if start + PAGE_SIZE < len(rows):
        buttons.append((texts.NEXT, ClientAction(action="page", booking_id=0, page=page + 1).pack()))
    body = f"<b>{texts.MY_BOOKINGS}</b>" if rows else texts.NO_BOOKINGS
    return body, keyboard(*buttons, BACK_MENU)


@router.callback_query(F.data == "my")
@router.callback_query(ClientAction.filter(F.action == "page"))
async def my_bookings(
    callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database,
    callback_data: ClientAction | None = None,
) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    body, markup = await my_bookings_screen(db, callback.from_user.id, callback_data.page if callback_data else 0)
    await edit_screen(bot, callback.message.chat.id, callback.message.message_id, body, markup)


@router.callback_query(ClientAction.filter(F.action.in_({"open", "reminder"})))
async def open_booking(
    callback: CallbackQuery, callback_data: ClientAction, db: Database, bot: Bot,
) -> None:
    row = await db.client_booking(callback.from_user.id, callback_data.booking_id)
    if row is None or row["status"] not in {"booked", "confirmed"} or time_has_passed(
        date.fromisoformat(row["visit_date"]), row["end_min"], studio_now(),
    ):
        await callback.answer(texts.BOOKING_UNAVAILABLE, show_alert=True)
        return
    await callback.answer()
    cancel = (texts.CANCEL_BOOKING, ClientAction(action="cancelled", booking_id=row["id"]).pack())
    if callback_data.action == "reminder":
        await callback.message.answer(
            texts.REMINDER + "\n\n" + booking_text(row),
            reply_markup=keyboard(
                (texts.CONFIRM_VISIT, ClientAction(action="confirmed", booking_id=row["id"]).pack()),
                cancel,
            ),
        )
        return
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, booking_text(row),
        keyboard(cancel, BACK_LIST, BACK_MENU),
    )


@router.callback_query(ClientAction.filter(F.action.in_({"confirmed", "cancelled"})))
async def update_booking(
    callback: CallbackQuery, callback_data: ClientAction, db: Database, bot: Bot,
) -> None:
    updated = await db.client_action(callback.from_user.id, callback_data.booking_id, callback_data.action)
    if not updated:
        await callback.answer(texts.BOOKING_UNAVAILABLE, show_alert=True)
        return
    await callback.answer()
    if callback_data.action == "confirmed":
        markup = keyboard(
            (texts.CANCEL_BOOKING, ClientAction(action="cancelled", booking_id=callback_data.booking_id).pack()),
            BACK_LIST, BACK_MENU,
        )
        row = await db.client_booking(callback.from_user.id, callback_data.booking_id)
        body = texts.VISIT_CONFIRMED + "\n\n" + booking_text(row)
    else:
        markup = keyboard(BACK_LIST, BACK_MENU)
        body = texts.BOOKING_CANCELLED
    await edit_screen(bot, callback.message.chat.id, callback.message.message_id, body, markup)
