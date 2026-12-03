import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.telegram.admin import main_menu
from app.telegram.bot import create_bot, register_bot_commands


async def main() -> None:
    settings = get_settings()
    bot = create_bot()
    try:
        await register_bot_commands(bot)
        admins = sorted(settings.admin_ids)
        if not admins:
            print("No administrator IDs configured")
            return
        for admin_id in admins:
            await bot.send_message(
                admin_id,
                "<b>XAU_ScaleLab Administration</b>\nPrecision Through Analysis.",
                reply_markup=main_menu(),
                parse_mode="HTML",
            )
        print(f"Inline menu sent to {len(admins)} administrator(s)")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
