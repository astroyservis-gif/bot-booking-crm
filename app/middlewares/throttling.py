from collections import OrderedDict
from time import monotonic

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery

import texts


class CallbackThrottle(BaseMiddleware):
    def __init__(self, interval: float = 0.8, capacity: int = 4096) -> None:
        self.interval = interval
        self.capacity = capacity
        self.recent: OrderedDict[tuple, float] = OrderedDict()

    async def __call__(self, handler, event: CallbackQuery, data):
        key = (
            event.from_user.id,
            event.message.chat.id if event.message else None,
            event.message.message_id if event.message else event.inline_message_id,
            event.data,
        )
        now = monotonic()
        while self.recent and next(iter(self.recent.values())) <= now - self.interval:
            self.recent.popitem(last=False)
        if key in self.recent:
            await event.answer(texts.DUPLICATE_CLICK)
            return None
        self.recent[key] = now
        if len(self.recent) > self.capacity:
            self.recent.popitem(last=False)
        return await handler(event, data)
