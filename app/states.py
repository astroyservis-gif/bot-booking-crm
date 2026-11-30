from aiogram.fsm.state import State, StatesGroup


class BookingForm(StatesGroup):
    service = State()
    master = State()
    day = State()
    slot = State()
    consent = State()
    name = State()
    phone = State()
    confirm = State()


class BlockForm(StatesGroup):
    master = State()
    day = State()
    slot = State()


class LeadForm(StatesGroup):
    niche = State()
    consent = State()
    contact = State()
    confirm = State()
