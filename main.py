import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats

import texts
from app.database import Database
from app.handlers import admin, booking, lead, user, visits
from app.middlewares.throttling import CallbackThrottle
from config import Settings


async def configure_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description=texts.START_COMMAND),
            BotCommand(command="book", description=texts.BOOK),
            BotCommand(command="my", description=texts.MY_BOOKINGS),
            BotCommand(command="admin", description=texts.OWNER),
        ],
        scope=BotCommandScopeAllPrivateChats(),
    )


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage(), events_isolation=SimpleEventIsolation())
    dp.startup.register(configure_commands)
    dp.callback_query.outer_middleware(CallbackThrottle())
    dp.include_routers(user.router, admin.router, booking.router, visits.router, lead.router, user.fallback_router)
    return dp


async def main() -> None:
    settings = Settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    db = Database(settings.database_path)
    dp = create_dispatcher()
    async with Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    ) as bot:
        try:
            await db.connect()
            await dp.start_polling(bot, db=db, settings=settings, close_bot_session=False)
        finally:
            await db.close()


if __name__ == "__main__":
    asyncio.run(main())
