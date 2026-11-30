from aiogram.fsm.state import State, StatesGroup


class LeadForm(StatesGroup):
    details = State()
    consent = State()
    manual_contact = State()
    confirm_contact = State()


class BroadcastForm(StatesGroup):
    text = State()
    confirm = State()
