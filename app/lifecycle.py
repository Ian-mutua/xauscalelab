from contextlib import asynccontextmanager
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import FastAPI
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.config import get_settings
from app.database.connection import create_schema
from app.market.price_service import PriceService
from app.telegram.bot import create_bot, create_dispatcher, register_bot_commands
from app.telegram.publisher import TelegramPublisher
from app.workers.content_worker import publish_scheduled_content
from app.services.runtime_settings import automation_enabled, set_setting
from app.services.runtime_health import set_last_error, set_scheduler_running
from app.utils.logging import setup_logging

logger = setup_logging()


async def scheduled_content(publisher: TelegramPublisher, price_service: PriceService) -> None:
    started_at = datetime.now(timezone.utc).isoformat()
    await set_setting("scheduler_last_started", started_at)
    await set_setting("scheduler_status", "running")
    try:
        published = await publish_scheduled_content(publisher, price_service)
    except Exception as exc:
        await set_setting("scheduler_status", f"failed:{type(exc).__name__}")
        await set_setting("content_selection_status", f"failed:{type(exc).__name__}")
        await set_setting("scheduler_last_error", type(exc).__name__)
        set_last_error(f"Scheduled content: {type(exc).__name__}")
        raise
    await set_setting("scheduler_last_completed", datetime.now(timezone.utc).isoformat())
    await set_setting("scheduler_last_outcome", "published" if published else "no_publication")
    await set_setting("scheduler_status", "running")
    await set_setting("scheduler_last_error", "")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await create_schema()
    bot = create_bot()
    dispatcher = create_dispatcher()
    publisher = TelegramPublisher(bot)
    price_service = PriceService()
    scheduler = AsyncIOScheduler(timezone=settings.timezone)

    try:
        await bot.get_me()
        await register_bot_commands(bot)
        try:
            await price_service.initialize()
            state, age, _ = price_service.market_state()
            logger.info(
                "Market data probe for %s: state=%s age=%ss",
                price_service.symbol,
                state,
                age,
            )
        except Exception as exc:
            logger.error("Market data initialization failed: %s", type(exc).__name__)
        is_enabled = await automation_enabled(
            default=settings.content_enabled and not settings.publishing_paused
        )
        settings.publishing_paused = not is_enabled
        scheduler.add_job(
            scheduled_content,
            "interval",
            minutes=10,
            args=[publisher, price_service],
            id="autonomous_content",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            next_run_time=datetime.now(ZoneInfo(settings.timezone)) + timedelta(seconds=5),
        )
        scheduler.start()
        set_scheduler_running(True)
        next_job = scheduler.get_job("autonomous_content")
        if next_job and next_job.next_run_time:
            await set_setting("scheduler_next_run", next_job.next_run_time.isoformat())
        polling_task = asyncio.create_task(
            dispatcher.start_polling(bot, publisher=publisher, price_service=price_service)
        )
        app.state.bot = bot
        app.state.scheduler = scheduler
        app.state.publisher = publisher
        app.state.price_service = price_service
        logger.info("XAU_ScaleLab lifecycle started")
        yield
    finally:
        if "polling_task" in locals():
            polling_task.cancel()
            try:
                await polling_task
            except asyncio.CancelledError:
                pass
        if scheduler.running:
            scheduler.shutdown(wait=False)
        set_scheduler_running(False)
        await bot.session.close()
