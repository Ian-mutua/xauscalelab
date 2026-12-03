from aiogram import Bot
from aiogram.types import BufferedInputFile
from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest
import asyncio
import logging
from app.config import get_settings


logger = logging.getLogger("xau_scalelab.telegram")


class TelegramPublisher:
    def __init__(self, bot: Bot):
        self.bot = bot
        self.settings = get_settings()
        self.last_photo_succeeded = False

    async def text(self, text: str) -> int | None:
        if self.settings.publishing_paused:
            return None
        for attempt in range(3):
            try:
                message = await self.bot.send_message(
                    self.settings.channel,
                    text,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
                return message.message_id
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after + 1)
            except TelegramBadRequest:
                raise
        return None

    async def photo(self, photo_url: str, caption: str) -> int | None:
        self.last_photo_succeeded = False
        if self.settings.publishing_paused:
            return None
        try:
            message = await self.bot.send_photo(
                self.settings.channel,
                photo_url,
                caption=caption,
                parse_mode="HTML",
            )
            self.last_photo_succeeded = True
            return message.message_id
        except Exception as exc:
            self.last_photo_succeeded = False
            logger.warning("Photo publication failed; publishing caption as text (%s)", type(exc).__name__)
            return await self.text(caption)

    async def photo_bytes(self, image: bytes, caption: str, filename: str = "xau-context.png") -> int | None:
        self.last_photo_succeeded = False
        if self.settings.publishing_paused:
            return None
        try:
            message = await self.bot.send_photo(
                self.settings.channel,
                BufferedInputFile(image, filename=filename),
                caption=caption,
                parse_mode="HTML",
            )
            self.last_photo_succeeded = True
            return message.message_id
        except Exception as exc:
            logger.warning("Generated chart publication failed; publishing caption as text (%s)", type(exc).__name__)
            return await self.text(caption)

    async def poll(self, question: str, options: list[str]) -> str | None:
        if self.settings.publishing_paused:
            return None
        message = await self.bot.send_poll(
            self.settings.channel,
            question=question,
            options=options,
            is_anonymous=True,
        )
        return message.poll.id if message.poll else None
