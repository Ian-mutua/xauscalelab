from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand, BotCommandScopeChat
from app.config import get_settings
from app.telegram.admin import router


def create_bot() -> Bot:
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing")
    return Bot(token=settings.telegram_bot_token)


def create_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher


async def register_bot_commands(bot: Bot) -> None:
    commands = [
        BotCommand(command="start", description="Open the administration menu"),
        BotCommand(command="status", description="Show application health"),
        BotCommand(command="performance", description="Show publishing performance"),
        BotCommand(command="market", description="Show market data status"),
        BotCommand(command="news_status", description="Show news service status"),
        BotCommand(command="calendar", description="Show economic calendar"),
        BotCommand(command="signals", description="Show recent analytical signals"),
        BotCommand(command="channel", description="Show channel activity"),
        BotCommand(command="history", description="Show recent publications"),
        BotCommand(command="settings", description="Show system settings"),
        BotCommand(command="logs", description="Show the latest error"),
        BotCommand(command="pause", description="Pause autonomous publishing"),
        BotCommand(command="resume", description="Resume autonomous publishing"),
        BotCommand(command="help", description="List administrator commands"),
    ]
    await bot.set_my_commands(commands)

    settings = get_settings()
    for admin_id in settings.admin_ids:
        await bot.set_my_commands(
            commands,
            scope=BotCommandScopeChat(chat_id=admin_id),
        )
