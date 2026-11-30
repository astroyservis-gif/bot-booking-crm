import logging
from html import escape

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError

import texts
from config import Settings

logger = logging.getLogger(__name__)


async def notify_lead(
    settings: Settings, lead_id: int, user_id: int, username: str | None,
    niche: str, contact: str, consent_at: str,
) -> str:
    token = settings.hub_bot_token.get_secret_value()
    recipient_id = settings.hub_recipient_id
    if not token or recipient_id is None:
        return "not_configured"
    body = texts.LEAD_NOTIFICATION.format(
        lead_id=lead_id, user_id=user_id, username=escape(f"@{username}") if username else "—",
        niche=escape(niche), contact=escape(contact), consent_at=escape(consent_at),
    )
    try:
        async with Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML)) as hub:
            await hub.send_message(recipient_id, body)
    except (TelegramAPIError, TimeoutError) as error:
        logger.warning("Hub notification for lead %s failed (%s)", lead_id, type(error).__name__)
        return "failed"
    return "sent"
