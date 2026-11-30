import logging
from html import escape

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError

import texts
from app.database import LeadType
from config import Settings


logger = logging.getLogger(__name__)


async def send_notification(bot: Bot, chat_id: int, body: str, lead_id: int) -> None:
    try:
        await bot.send_message(chat_id, body)
    except TelegramAPIError as error:
        logger.warning("Lead %s notification to %s failed (%s)", lead_id, chat_id, type(error).__name__)


async def notify_lead(
    bot: Bot, settings: Settings, lead_id: int, user_id: int, username: str | None,
    lead_type: LeadType, details: str, contact: str, consent_at: str,
) -> None:
    display_contact = escape(contact)
    if contact == f"tg://user?id={user_id}":
        display_contact = f'<a href="{display_contact}">Открыть профиль Telegram</a>'
    body = texts.LEAD_NOTIFICATION.format(
        lead_id=lead_id, lead_type=texts.LEAD_TYPES[lead_type], user_id=user_id,
        username=escape(f"@{username}") if username else "—", details=escape(details),
        contact=display_contact, consent_at=escape(consent_at),
    )
    if lead_type == "dev_demo":
        token = settings.hub_bot_token.get_secret_value()
        if not token:
            logger.warning("Lead %s saved, HUB_BOT_TOKEN is missing", lead_id)
            return
        async with Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML)) as hub:
            await send_notification(hub, settings.dev_admin_id, body, lead_id)
        return

    recipients = dict.fromkeys(settings.admins)
    if settings.manager_chat_id:
        recipients[settings.manager_chat_id] = None
    if not recipients:
        logger.warning("Lead %s saved, client notification recipients are not configured", lead_id)
    for chat_id in recipients:
        await send_notification(bot, chat_id, body, lead_id)
