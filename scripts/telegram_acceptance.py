import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.telegram.bot import create_bot
from app.config import get_settings


async def main() -> None:
    settings = get_settings()
    bot = create_bot()
    try:
        me = await bot.get_me()
        print(f"Bot identity: @{me.username}")
        try:
            chat = await bot.get_chat(settings.channel)
            print(f"Channel: {chat.title or chat.username} (ID {chat.id})")
        except Exception as exc:
            print(f"Channel access failed: {exc}")
            return
        try:
            message = await bot.send_message(
                settings.channel,
                "🟡 XAU_ScaleLab Telegram acceptance test\nPrecision Through Analysis.",
            )
            print(f"Text publication: OK (message {message.message_id})")
        except Exception as exc:
            print(f"Text publication failed: {exc}")
        try:
            poll = await bot.send_poll(
                settings.channel,
                "XAU_ScaleLab poll test: What is your gold-market outlook?",
                ["Bullish", "Bearish", "Neutral"],
                is_anonymous=True,
            )
            print(f"Poll publication: OK ({poll.poll.id if poll.poll else 'unknown'})")
        except Exception as exc:
            print(f"Poll publication failed: {exc}")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
