from datetime import date, timedelta
from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import texts
from app.database import Database
from app.keyboards import BACK_MENU, OwnerAction, grid_keyboard, keyboard
from app.schedule import SLOT_STEP, clock_label, dates_from, studio_now
from app.screens import current_screen, edit_screen, reset_form, show_form
from app.services.integrations import booking_webhook, bookings_csv
from app.states import BlockForm

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(
    F.message.func(lambda msg: isinstance(msg, Message)), F.message.chat.type == ChatType.PRIVATE,
)
BACK = (texts.BACK_OWNER, "owner")
WEEK = 7
PAGE_SIZE = 10
MAX_FIRST_DAY = date.max - timedelta(days=WEEK - 1)


def owner_button(label: str, action: str, value: int = 0, page: int = 0) -> tuple[str, str]:
    return label, OwnerAction(action=action, value=value, page=page).pack()


def owner_keyboard():
    return keyboard(
        owner_button(texts.OWNER_BOOKINGS, "calendar"),
        owner_button(texts.BLOCK_BUTTON, "block"),
        owner_button(texts.ANALYTICS_BUTTON, "stats"),
        BACK_MENU,
    )


def calendar(first: date, select: str, navigate: str, earliest: date = date.min):
    footer = []
    if first > earliest:
        prev = max(earliest.toordinal(), first.toordinal() - WEEK)
        footer.append(owner_button(texts.PREV, navigate, prev))
    if first < MAX_FIRST_DAY:
        following = min(MAX_FIRST_DAY.toordinal(), first.toordinal() + WEEK)
        footer.append(owner_button(texts.NEXT, navigate, following))
    return grid_keyboard([
        owner_button(day.strftime("%d.%m.%Y"), select, day.toordinal()) for day in dates_from(first, WEEK)
    ], *footer, BACK)


@router.message(Command("admin", "crm"))
async def owner_command(message: Message, state: FSMContext) -> None:
    await reset_form(message, state)
    await message.answer(texts.OWNER_HOME, reply_markup=owner_keyboard())


@router.callback_query(F.data == "owner")
async def owner_home(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, texts.OWNER_HOME, owner_keyboard(),
    )


@router.callback_query(OwnerAction.filter(F.action == "calendar"))
async def owner_calendar(
    callback: CallbackQuery, callback_data: OwnerAction, state: FSMContext, bot: Bot,
) -> None:
    first = callback_data.value or studio_now().date().toordinal()
    if first > MAX_FIRST_DAY.toordinal():
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await reset_form(callback.message, state)
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, texts.CHOOSE_OWNER_DAY,
        calendar(date.fromordinal(first), "day", "calendar"),
    )


@router.callback_query(OwnerAction.filter(F.action == "day"))
async def owner_day(
    callback: CallbackQuery, callback_data: OwnerAction, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if not 1 <= callback_data.value <= date.max.toordinal():
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await reset_form(callback.message, state)
    day = date.fromordinal(callback_data.value)
    rows = await db.owner_bookings(callback.from_user.id, day)
    page = min(callback_data.page, max(0, (len(rows) - 1) // PAGE_SIZE))
    start = page * PAGE_SIZE
    choices = [
        owner_button(texts.OWNER_CHOICE.format(
            id=row["id"], time=clock_label(row["start_min"]), master=row["master"],
            status=texts.STATUS[row["status"]],
        ), "open", row["id"], page)
        for row in rows[start:start + PAGE_SIZE]
    ]
    if page:
        choices.append(owner_button(texts.PREV, "day", day.toordinal(), page - 1))
    if start + PAGE_SIZE < len(rows):
        choices.append(owner_button(texts.NEXT, "day", day.toordinal(), page + 1))
    summary = texts.OWNER_SUMMARY.format(count=len(rows)) if rows else texts.NO_OWNER_BOOKINGS
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.OWNER_DAY.format(day=day.strftime("%d.%m.%Y"), summary=summary),
        keyboard(*choices, owner_button(texts.BACK_DATES, "calendar", min(
            day.toordinal(), MAX_FIRST_DAY.toordinal(),
        )), BACK),
    )


@router.callback_query(OwnerAction.filter(F.action.in_({"open", "paid", "cancelled", "webhook"})))
async def owner_manage(
    callback: CallbackQuery, callback_data: OwnerAction, state: FSMContext, bot: Bot, db: Database,
) -> None:
    owner_id, booking_id = callback.from_user.id, callback_data.value
    action = callback_data.action
    if action in {"paid", "cancelled"} and not await db.owner_action(owner_id, booking_id, action):
        await callback.answer(texts.BOOKING_UNAVAILABLE, show_alert=True)
        return
    row = await db.owner_booking(owner_id, booking_id)
    if row is None or (action == "webhook" and row["service_id"] is None):
        await callback.answer(texts.BOOKING_UNAVAILABLE, show_alert=True)
        return
    await callback.answer()
    await reset_form(callback.message, state)
    day = date.fromisoformat(row["visit_date"])
    back_to_day = owner_button(texts.BACK_DAY, "day", day.toordinal(), callback_data.page)
    if action == "webhook":
        body = texts.WEBHOOK_PREVIEW.format(payload=escape(booking_webhook(row)))
        buttons = [owner_button(texts.BACK_BOOKING, "open", row["id"], callback_data.page)]
    else:
        body = texts.OWNER_DETAILS.format(
            id=row["id"], day=day.strftime("%d.%m.%Y"), start=clock_label(row["start_min"]),
            end=clock_label(row["end_min"]), master=escape(row["master"]),
            service=escape(row["service"] or "—"), status=texts.STATUS[row["status"]],
        )
        buttons = []
        if row["service_id"] is not None:
            body += texts.OWNER_CLIENT.format(
                name=escape(row["name"]), phone=escape(row["phone"]), price=row["price"],
            )
            if row["status"] in {"booked", "confirmed"}:
                buttons.append(owner_button(texts.PAID_BUTTON, "paid", row["id"], callback_data.page))
        if row["status"] != "cancelled":
            buttons.append(owner_button(texts.RELEASE_BUTTON, "cancelled", row["id"], callback_data.page))
        if row["service_id"] is not None:
            buttons.append(owner_button(texts.WEBHOOK_BUTTON, "webhook", row["id"], callback_data.page))
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, body, keyboard(*buttons, back_to_day, BACK),
    )


@router.callback_query(OwnerAction.filter(F.action == "block"))
async def block_start(callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    masters = [
        owner_button(master["name"], "blockmaster", master["id"]) for master in await db.masters()
    ]
    await show_form(
        callback.message, bot, state, BlockForm.master, texts.BLOCK_MASTER, keyboard(*masters, BACK),
    )


async def block_dates(message: Message, bot: Bot, state: FSMContext, first: date, **data) -> None:
    await show_form(
        message, bot, state, BlockForm.day, texts.CHOOSE_DAY,
        calendar(first, "blockday", "blockdates", studio_now().date()), **data,
    )


@router.callback_query(BlockForm.master, OwnerAction.filter(F.action == "blockmaster"))
async def block_master(
    callback: CallbackQuery, callback_data: OwnerAction, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if not await current_screen(callback, state) or await db.master(callback_data.value) is None:
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await block_dates(callback.message, bot, state, studio_now().date(), master_id=callback_data.value)


@router.callback_query(BlockForm.day, OwnerAction.filter(F.action == "blockdates"))
@router.callback_query(BlockForm.slot, OwnerAction.filter(F.action == "blockdates"))
async def block_calendar(
    callback: CallbackQuery, callback_data: OwnerAction, state: FSMContext, bot: Bot,
) -> None:
    today = studio_now().date()
    first = max(today.toordinal(), callback_data.value)
    if first > MAX_FIRST_DAY.toordinal() or not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await block_dates(callback.message, bot, state, date.fromordinal(first))


async def block_times(
    message: Message, bot: Bot, state: FSMContext, db: Database, day: date, notice: str = "",
) -> None:
    data = await state.get_data()
    slots = await db.available_slots(day, SLOT_STEP, data["master_id"])
    title = texts.BLOCK_TIMES.format(day=day.strftime("%d.%m.%Y"))
    body = "\n\n".join(part for part in (title, notice, "" if slots else texts.NO_SLOTS) if part)
    await show_form(
        message, bot, state, BlockForm.slot, body,
        grid_keyboard([owner_button(clock_label(start), "blockslot", start) for start in slots],
                      owner_button(texts.BACK_DATES, "blockdates"), BACK), day=day.isoformat(),
    )


@router.callback_query(BlockForm.day, OwnerAction.filter(F.action == "blockday"))
async def block_day(
    callback: CallbackQuery, callback_data: OwnerAction, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if (
        not studio_now().date().toordinal() <= callback_data.value <= date.max.toordinal()
        or not await current_screen(callback, state)
    ):
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await block_times(callback.message, bot, state, db, date.fromordinal(callback_data.value))


@router.callback_query(BlockForm.slot, OwnerAction.filter(F.action == "blockslot"))
async def block_slot(
    callback: CallbackQuery, callback_data: OwnerAction, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if not await current_screen(callback, state) or not 0 <= callback_data.value < 24 * 60:
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    data = await state.get_data()
    day = date.fromisoformat(data["day"])
    master = await db.master(data["master_id"])
    start = callback_data.value
    if not await db.block_slot(callback.from_user.id, master["id"], day, start):
        await block_times(callback.message, bot, state, db, day, texts.SLOT_TAKEN)
        return
    body = texts.BLOCKED.format(
        day=day.strftime("%d.%m.%Y"), start=clock_label(start),
        end=clock_label(start + SLOT_STEP), master=escape(master["name"]),
    )
    await state.clear()
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id, body,
        keyboard(owner_button(texts.OWNER_BOOKINGS, "day", day.toordinal()), BACK),
    )


@router.callback_query(OwnerAction.filter(F.action == "stats"))
async def analytics(callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.ANALYTICS.format(**await db.analytics(callback.from_user.id)),
        keyboard(owner_button(texts.EXPORT_BUTTON, "csv"), BACK),
    )


@router.callback_query(OwnerAction.filter(F.action == "csv"))
async def export(callback: CallbackQuery, db: Database) -> None:
    await callback.answer()
    rows = await db.export_bookings(callback.from_user.id)
    document = BufferedInputFile(bookings_csv(rows), texts.CSV_FILENAME)
    await callback.message.answer_document(document, protect_content=True)
