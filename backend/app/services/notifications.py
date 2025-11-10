import logging
from typing import Optional

import httpx

from ..config import Settings

logger = logging.getLogger(__name__)


async def send_telegram_message(settings: Settings, message: str) -> None:
    config = settings.telegram
    if not (config.enabled and config.bot_token and config.chat_id):
        return
    url = f"https://api.telegram.org/bot{config.bot_token}/sendMessage"
    data = {"chat_id": config.chat_id, "text": message, "parse_mode": "Markdown"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.post(url, data=data)
            response.raise_for_status()
        except Exception as exc:
            logger.exception("Failed to send Telegram message: %s", exc)

