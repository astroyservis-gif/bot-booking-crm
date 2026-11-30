from datetime import date
from html import escape
from uuid import uuid4

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

import texts
from app.database import Database
from app.keyboards import BACK_MENU, BookingChoice, ClientAction, grid_keyboard, keyboard, phone_keyboard
from app.schedule import BOOKING_DAYS, clock_label, dates_from, studio_now, utc_timestamp
from app.screens import close_phone_prompt, current_screen, edit_screen, reset_form, show_form
from app.services.contacts import normalize_phone
from app.states import BookingForm

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(
    F.message.func(lambda msg: isinstance(msg, Message)), F.message.chat.type == ChatType.PRIVATE,
)
DATE_BACK = (texts.BACK_DATES, BookingChoice(action="dates").pack())


def booking_text(row) -> str:
    return texts.BOOKING_DETAILS.format(
        id=row["id"], service=escape(row["service"]), master=escape(row["master"]),
        day=date.fromisoformat(row["visit_date"]).strftime("%d.%m.%Y"),
        start=clock_label(row["start_min"]), end=clock_label(row["end_min"]),
        status=texts.STATUS[row["status"]],
    )


async def check_screen(callback: CallbackQuery, state: FSMContext) -> bool:
    if not await current_screen(callback, state):
        await callback.answer(texts.EXPIRED_BUTTON)
        return False
    return True


async def service_keyboard(db: Database) -> InlineKeyboardMarkup:
    return keyboard(*[
        (texts.SERVICE_LINE.format(**row), BookingChoice(action="service", value=row["id"]).pack())
        for row in await db.services()
    ], BACK_MENU)


@router.callback_query(F.data == "book")
async def start(callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    await callback.answer()
    await reset_form(callback.message, state)
    await show_form(
        callback.message, bot, state, BookingForm.service, texts.CHOOSE_SERVICE, await service_keyboard(db),
    )


@router.callback_query(BookingForm.service, BookingChoice.filter(F.action == "service"))
async def select_service(
    callback: CallbackQuery, callback_data: BookingChoice, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if not await check_screen(callback, state):
        return
    service = await db.service(callback_data.value)
    if service is None:
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    masters = [(texts.ANY_MASTER, BookingChoice(action="master").pack())] + [
        (row["name"], BookingChoice(action="master", value=row["id"]).pack()) for row in await db.masters()
    ]
    await show_form(
        callback.message, bot, state, BookingForm.master, texts.CHOOSE_MASTER,
        keyboard(*masters, BACK_MENU), service_id=service["id"],
    )


async def show_days(message: Message, state: FSMContext, bot: Bot, **data) -> None:
    days = dates_from(studio_now().date(), BOOKING_DAYS)
    await show_form(
        message, bot, state, BookingForm.day, texts.CHOOSE_DAY,
        grid_keyboard([
            (day.strftime("%d.%m"), BookingChoice(action="day", value=day.toordinal()).pack())
            for day in days
        ], BACK_MENU), **data,
    )


@router.callback_query(BookingForm.master, BookingChoice.filter(F.action == "master"))
async def select_master(
    callback: CallbackQuery, callback_data: BookingChoice, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if not await check_screen(callback, state):
        return
    if callback_data.value and await db.master(callback_data.value) is None:
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    await show_days(callback.message, state, bot, master_id=callback_data.value)


@router.callback_query(BookingForm.slot, BookingChoice.filter(F.action == "dates"))
async def back_to_days(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if await check_screen(callback, state):
        await callback.answer()
        await show_days(callback.message, state, bot)


async def show_slots(
    message: Message, state: FSMContext, bot: Bot, db: Database, day: date, notice: str = "",
) -> None:
    data = await state.get_data()
    service = await db.service(data["service_id"])
    slots = await db.available_slots(day, service["duration_min"], data["master_id"])
    title = texts.CHOOSE_SLOT.format(day=day.strftime("%d.%m.%Y"))
    body = "\n\n".join(part for part in (title, notice, "" if slots else texts.NO_SLOTS) if part)
    await show_form(
        message, bot, state, BookingForm.slot, body,
        grid_keyboard([
            (clock_label(slot), BookingChoice(action="slot", value=slot).pack()) for slot in slots
        ], DATE_BACK, BACK_MENU), day=day.isoformat(),
    )


@router.callback_query(BookingForm.day, BookingChoice.filter(F.action == "day"))
async def select_day(
    callback: CallbackQuery, callback_data: BookingChoice, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if not await check_screen(callback, state):
        return
    days = {day.toordinal(): day for day in dates_from(studio_now().date(), BOOKING_DAYS)}
    if callback_data.value not in days:
        await callback.answer(texts.EXPIRED_BUTTON)
        await show_days(callback.message, state, bot)
        return
    await callback.answer()
    await show_slots(callback.message, state, bot, db, days[callback_data.value])


@router.callback_query(BookingForm.slot, BookingChoice.filter(F.action == "slot"))
async def select_slot(
    callback: CallbackQuery, callback_data: BookingChoice, state: FSMContext, bot: Bot, db: Database,
) -> None:
    if not await check_screen(callback, state):
        return
    await callback.answer()
    data = await state.get_data()
    day = date.fromisoformat(data["day"])
    service = await db.service(data["service_id"])
    slots = await db.available_slots(day, service["duration_min"], data["master_id"])
    if callback_data.value not in slots:
        await show_slots(callback.message, state, bot, db, day, texts.SLOT_TAKEN)
        return
    if data.get("phone"):
        request_id = uuid4().hex
        body, markup = await booking_preview(db, data, callback_data.value, data["phone"], request_id)
        await show_form(
            callback.message, bot, state, BookingForm.confirm, body, markup,
            start=callback_data.value, request_id=request_id,
        )
        return
    await show_form(
        callback.message, bot, state, BookingForm.consent,
        texts.ASK_BOOKING_CONSENT + "\n\n" + texts.BOOKING_CONSENT,
        keyboard((texts.ALLOW_INPUT, "book:consent"), BACK_MENU), start=callback_data.value,
    )


@router.callback_query(BookingForm.consent, F.data == "book:consent")
async def consent(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if await check_screen(callback, state):
        await callback.answer()
        await show_form(
            callback.message, bot, state, BookingForm.name, texts.ASK_NAME, keyboard(BACK_MENU),
            consent_at=utc_timestamp(),
        )


@router.message(BookingForm.name)
async def enter_name(message: Message, state: FSMContext) -> None:
    name = " ".join((message.text or "").split())
    if not 2 <= len(name) <= 80 or not any(character.isalpha() for character in name):
        await message.answer(texts.NAME_INVALID)
        return
    prompt = await message.answer(texts.ASK_PHONE, reply_markup=phone_keyboard())
    await state.update_data(name=name, screen_id=prompt.message_id)
    await state.set_state(BookingForm.phone)


@router.message(BookingForm.phone, F.contact)
@router.message(BookingForm.phone, ~F.contact)
async def enter_phone(message: Message, state: FSMContext, db: Database) -> None:
    contact = message.contact
    if contact is not None and contact.user_id is not None and contact.user_id != message.from_user.id:
        await message.answer(texts.OTHER_CONTACT)
        return
    number = "+" + contact.phone_number.strip().lstrip("+") if contact else (message.text or "").strip()
    phone = normalize_phone(number)
    if phone is None:
        await message.answer(texts.PHONE_INVALID)
        return
    data = await state.get_data()
    await close_phone_prompt(message, data["screen_id"], texts.PHONE_ACCEPTED)
    request_id = uuid4().hex
    body, markup = await booking_preview(db, data, data["start"], phone, request_id)
    screen = await message.answer(body, reply_markup=markup)
    await state.update_data(screen_id=screen.message_id, phone=phone, request_id=request_id)
    await state.set_state(BookingForm.confirm)


async def booking_preview(
    db: Database, data: dict, start: int, phone: str, request_id: str,
) -> tuple[str, InlineKeyboardMarkup]:
    service = await db.service(data["service_id"])
    master = await db.master(data["master_id"]) if data["master_id"] else None
    body = texts.BOOKING_PREVIEW.format(
        service=escape(service["name"]), price=service["price"],
        day=date.fromisoformat(data["day"]).strftime("%d.%m.%Y"), time=clock_label(start),
        master=escape(master["name"]) if master else texts.ANY_MASTER,
        name=escape(data["name"]), phone=escape(phone),
    )
    return body, keyboard((texts.CONFIRM_BOOKING, f"book:save:{request_id}"), BACK_MENU)


@router.callback_query(BookingForm.confirm, F.data.startswith("book:save:"))
async def confirm(callback: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    if not await check_screen(callback, state):
        return
    data = await state.get_data()
    if callback.data != f"book:save:{data['request_id']}":
        await callback.answer(texts.EXPIRED_BUTTON)
        return
    await callback.answer()
    day = date.fromisoformat(data["day"])
    row = await db.create_booking(
        data["request_id"], callback.from_user.id, data["service_id"], data["master_id"], day,
        data["start"], data["name"], data["phone"], data["consent_at"],
    )
    if row is None:
        if day < studio_now().date():
            await show_days(callback.message, state, bot)
        else:
            await show_slots(callback.message, state, bot, db, day, texts.SLOT_TAKEN)
        return
    await edit_screen(
        bot, callback.message.chat.id, callback.message.message_id,
        texts.BOOKED + "\n\n" + booking_text(row),
        keyboard(
            (texts.TEST_REMINDER, ClientAction(action="reminder", booking_id=row["id"]).pack()),
            (texts.MY_BOOKINGS, "my"), BACK_MENU,
        ),
    )
    await state.clear()
