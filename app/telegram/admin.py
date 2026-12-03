from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from app.analysis.engine import analyse
from app.market.price_service import PriceService
from app.news.providers import NewsProvider
from app.news.summarizer import summarize_article
from app.telegram.publisher import TelegramPublisher
from app.content.engine import education, question
from app.utils.time import format_eat
from datetime import datetime, timedelta, timezone
from app.config import get_settings
from app.database.connection import SessionLocal
from app.database.models import ContentHistory
from app.services.runtime_settings import automation_enabled, get_setting, set_automation_enabled
from app.services.runtime_health import last_error, scheduler_running, uptime_seconds, set_last_error
from app.workers.content_worker import publish_scheduled_content
from sqlalchemy import select, text
from html import escape


router = Router()


def authorized(message: Message) -> bool:
    return bool(message.from_user and message.from_user.id in get_settings().admin_ids)


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 System Status", callback_data="health"),
         InlineKeyboardButton(text="📈 Performance", callback_data="performance")],
        [InlineKeyboardButton(text="📡 Market Data Status", callback_data="market_status"),
         InlineKeyboardButton(text="📰 News Service Status", callback_data="news_status")],
        [InlineKeyboardButton(text="📅 Economic Calendar", callback_data="calendar"),
         InlineKeyboardButton(text="🎯 Signal Monitoring", callback_data="signals")],
        [InlineKeyboardButton(text="📢 Channel Activity", callback_data="channel"),
         InlineKeyboardButton(text="🗂 Content History", callback_data="history")],
        [InlineKeyboardButton(text="⚙️ System Settings", callback_data="system_settings"),
         InlineKeyboardButton(text="📋 Error Logs", callback_data="recent_errors")],
        [InlineKeyboardButton(text="⏸ Pause Automation", callback_data="pause"),
         InlineKeyboardButton(text="▶️ Resume Automation", callback_data="resume")],
    ])


def content_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗂 Recent Publications", callback_data="history"),
         InlineKeyboardButton(text="📈 Publishing Performance", callback_data="performance")],
        [InlineKeyboardButton(text="📢 Channel Activity", callback_data="channel"),
         InlineKeyboardButton(text="🏠 Main Menu", callback_data="main_menu")],
    ])


def system_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🟢 Application Status", callback_data="health"),
         InlineKeyboardButton(text="🔌 Market Data Status", callback_data="market_status")],
        [InlineKeyboardButton(text="📰 News Service Status", callback_data="news_status"),
         InlineKeyboardButton(text="📢 Telegram Publishing Status", callback_data="telegram_status")],
        [InlineKeyboardButton(text="⏱ Scheduler Status", callback_data="scheduler_status"),
         InlineKeyboardButton(text="🗄 Database Status", callback_data="database_status")],
        [InlineKeyboardButton(text="📋 Recent Errors", callback_data="recent_errors"),
         InlineKeyboardButton(text="🏠 Main Menu", callback_data="main_menu")],
    ])


async def recent_content(hours: int = 24, limit: int = 250) -> list[ContentHistory]:
    threshold = datetime.now(timezone.utc) - timedelta(hours=hours)
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(ContentHistory)
            .where(ContentHistory.created_at >= threshold)
            .order_by(ContentHistory.created_at.desc())
            .limit(limit)
        )
        return list(rows)


async def performance_text() -> str:
    rows = await recent_content(hours=168, limit=1000)
    now = datetime.now(timezone.utc)
    published_week = [
        row for row in rows
        if row.status == "published" and row.published_at
    ]
    published_day = [
        row for row in published_week
        if now - (
            row.published_at.replace(tzinfo=timezone.utc)
            if row.published_at.tzinfo is None else row.published_at
        ) <= timedelta(hours=24)
    ]
    failed = sum(row.status == "failed" for row in rows)
    by_category: dict[str, int] = {}
    for row in published_day:
        by_category[row.category] = by_category.get(row.category, 0) + 1
    category_lines = "\n".join(f"• {name}: {count}" for name, count in sorted(by_category.items())) or "• No posts recorded"
    latest = format_eat(published_week[0].published_at) if published_week else "None"
    duplicate_count = await get_setting("duplicate_prevented_count") or "0"
    photos = sum(row.image_source is not None for row in published_week)
    news = sum(row.category == "news" for row in published_week)
    markets = sum(row.category == "market" for row in published_week)
    education_posts = sum(row.category == "education" for row in published_week)
    questions = sum(row.category == "question" for row in published_week)
    polls = sum(row.category == "poll" for row in published_week)
    signals = sum(row.category == "signal" for row in published_week)
    signal_updates = sum(row.category == "signal_update" for row in published_week)
    calendar = sum(row.category == "calendar" for row in published_week)
    successful_rate = (
        len(published_week) / (len(published_week) + failed) * 100
        if published_week or failed else 0
    )
    return (
        "📈 <b>Publishing Performance</b>\n\n"
        f"Posts today: {len(published_day)}\nPosts this week: {len(published_week)}\n"
        f"News: {news} | Image-bearing reports with delivered images: {photos}\n"
        f"Market updates: {markets} | Education: {education_posts}\n"
        f"Questions: {questions} | Polls: {polls}\n"
        f"Calendar: {calendar} | Signal posts: {signals} | Signal updates: {signal_updates}\n"
        f"Publication success rate (7d): {successful_rate:.1f}%\nFailed publications (7d): {failed}\n"
        f"Duplicate candidates skipped: {duplicate_count}\n"
        f"Last successful publication: {latest}\n\n"
        f"<b>Category distribution</b>\n{category_lines}\n\n"
        "Signal performance and subscriber engagement are not inferred without tracked outcomes/data."
    )


async def history_text(hours: int = 168, limit: int = 12) -> str:
    rows = await recent_content(hours=hours, limit=limit)
    if not rows:
        return "🗂 No publication history is recorded for the selected period."
    lines = []
    for row in rows:
        title = row.title.replace("\n", " ")[:90]
        when = format_eat(row.published_at or row.created_at)
        lines.append(f"• <b>{row.category}</b> — {title} ({row.status}, {when})")
    return "🗂 <b>Recent Content History</b>\n\n" + "\n".join(lines)


async def calendar_text() -> str:
    settings = get_settings()
    if not settings.economic_calendar_api_key:
        return (
            "📅 Economic calendar: UNCONFIGURED.\n"
            "Set ECONOMIC_CALENDAR_API_KEY to a Finnhub API token. "
            "No events or reminders will be invented."
        )
    rows = await recent_content(hours=48, limit=100)
    events = [row for row in rows if row.category == "calendar" and row.status == "published"]
    service_state = await _recent_service_state(
        "calendar_status", "calendar_last_retrieval", 3600
    )
    if events:
        report = "\n\n".join(row.message_text for row in events[:8])
        return f"📅 <b>Economic Calendar</b>\nFeed: {service_state}\n\n{report}"
    return (
        f"📅 Economic calendar: {service_state}.\n"
        "No upcoming verified US medium/high-impact events were returned."
    )


async def automation_status(default: bool = True) -> str:
    active = await automation_enabled(default=default)
    return "ON" if active else "OFF"


def scheduler_state() -> str:
    return "RUNNING" if scheduler_running() else "STOPPED"


def safe_error(error: Exception) -> str:
    value = str(error)
    settings = get_settings()
    for secret in (settings.telegram_bot_token, settings.twelve_data_api_key, settings.news_api_key):
        if secret:
            value = value.replace(secret, "[redacted]")
    return escape(value[:240])


async def _recent_service_state(status_key: str, checked_key: str, max_age_seconds: int = 3600) -> str:
    status = await get_setting(status_key)
    if not status:
        return "NOT CHECKED"
    if status == "missing_credential":
        return "UNCONFIGURED"
    if status.startswith("failed:"):
        return f"FAILED ({escape(status.split(':', 1)[1])})"
    checked_at = await get_setting(checked_key)
    if not checked_at:
        return "NOT CHECKED"
    try:
        checked = datetime.fromisoformat(checked_at)
        if checked.tzinfo is None:
            checked = checked.replace(tzinfo=timezone.utc)
        age = int((datetime.now(timezone.utc) - checked.astimezone(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return "INVALID HEALTH TIMESTAMP"
    if age < 0:
        return "INVALID HEALTH TIMESTAMP"
    if age > max_age_seconds:
        return f"STALE ({age}s since last check)"
    if status == "available_no_relevant_image":
        return "AVAILABLE (no relevant licensed image found)"
    if status == "no_trade_conditions_met":
        return "CHECKED (NO TRADE)"
    return f"AVAILABLE ({age}s ago)"


async def system_status_text(bot, price_service: PriceService | None = None) -> str:
    settings = get_settings()
    automation = await automation_status(settings.content_enabled and not settings.publishing_paused)
    market_line = "Unavailable"
    market_status = "NOT CHECKED"
    try:
        service = price_service or PriceService()
        tick = await service.quote()
        market_status, age, _ = service.market_state()
        market_line = (
            f"{tick.mid:.2f} | {format_eat(tick.timestamp)} | age {age}s "
            f"(limit {settings.market_freshness_seconds}s)"
        )
    except Exception as exc:
        market_status = f"FAILED ({safe_error(exc)})"
        set_last_error(f"Market health check: {type(exc).__name__}")

    telegram_access = "UNAVAILABLE"
    try:
        me = await bot.get_me()
        chat = await bot.get_chat(settings.channel)
        member = await bot.get_chat_member(chat.id, me.id)
        can_post = member.status == "creator" or (
            member.status == "administrator" and bool(getattr(member, "can_post_messages", False))
        )
        telegram_access = "POST PERMISSION VERIFIED" if can_post else "BOT CANNOT POST TO CHANNEL"
    except Exception as exc:
        telegram_access = f"FAILED ({safe_error(exc)})"
        set_last_error(f"Telegram health check: {type(exc).__name__}")

    rows = await recent_content(hours=24)
    last_post = next((row for row in rows if row.status == "published" and row.published_at), None)
    last_post_text = format_eat(last_post.published_at) if last_post else "None recorded"
    publish_state = await get_setting("telegram_publish_status") or "NO SEND RESULT RECORDED"
    publish_state = escape(publish_state.upper())
    telegram_last_success = await get_setting("telegram_publish_last_success")
    if telegram_last_success:
        telegram_last_success = format_eat(datetime.fromisoformat(telegram_last_success))
    else:
        telegram_last_success = "None recorded"

    news_state = await _recent_service_state("news_status", "news_last_retrieval", 3600)
    image_state = await _recent_service_state(
        "image_retrieval_status", "image_retrieval_last_attempt", 3600
    )
    chart_state = await _recent_service_state(
        "chart_generation_status", "chart_generation_last_attempt", 3600
    )
    infographic_state = await _recent_service_state(
        "infographic_generation_status", "chart_generation_last_attempt", 3600
    )
    calendar_state = await _recent_service_state(
        "calendar_status", "calendar_last_retrieval", 3600
    )
    signal_state = await _recent_service_state(
        "signal_status", "signal_last_check", 3600
    )
    scheduler_last = await get_setting("scheduler_last_completed")
    scheduler_outcome = await get_setting("scheduler_last_outcome") or "No completed cycle"
    selection_state = await get_setting("content_selection_status") or "NOT CHECKED"
    selection_time = await get_setting("content_selection_last_attempt")
    scheduler_state_text = scheduler_state()
    if scheduler_last:
        scheduler_state_text += f" (last cycle {format_eat(datetime.fromisoformat(scheduler_last))}: {escape(scheduler_outcome)})"
    if selection_time:
        selection_state += f" ({format_eat(datetime.fromisoformat(selection_time))})"
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
        database_state = "CONNECTED"
    except Exception as exc:
        database_state = f"FAILED ({type(exc).__name__})"
        set_last_error(f"Database health check: {type(exc).__name__}")

    return (
        "🟡 <b>XAU_ScaleLab OPERATIONAL STATUS</b>\n\n"
        "Application: ONLINE\n"
        f"Market data: <b>{escape(market_status)}</b>\nLatest XAUUSD: {escape(market_line)}\n"
        f"News retrieval: <b>{news_state}</b>\n"
        f"Image retrieval: <b>{image_state}</b>\n"
        f"OHLC chart generation: <b>{chart_state}</b>\n"
        f"News infographic: <b>{infographic_state}</b>\n"
        f"Economic calendar: <b>{calendar_state}</b>\n"
        f"Signal analysis: <b>{signal_state}</b>\n"
        f"Telegram channel access: <b>{telegram_access}</b>\n"
        f"Telegram publishing: <b>{publish_state}</b>; last success {escape(telegram_last_success)}\n"
        f"Scheduler: <b>{scheduler_state_text}</b>\n"
        f"Autonomous content selection: <b>{escape(selection_state)}</b>\n"
        f"Database: <b>{escape(database_state)}</b>\n"
        f"Automation: {automation}\n"
        f"Last successful publication: {last_post_text}\n"
        f"Uptime: {uptime_seconds()} seconds\n"
        f"Last system error: {escape(last_error() or 'None')}"
    )


@router.message(Command("start"))
async def start(message: Message):
    if not authorized(message):
        await message.answer("This bot is private. Administrator access is required.")
        return
    await message.answer(
        "<b>XAU_ScaleLab Administration</b>\nPrecision Through Analysis.",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def help_command(message: Message):
    if authorized(message):
        await message.answer(
            "/status /performance /market /news_status /calendar /signals /channel\n"
            "/history /logs /settings /pause /resume /restart_status"
        )


@router.message(Command("status", "health"))
async def status_command(message: Message, price_service: PriceService):
    if not authorized(message):
        await message.answer("Unauthorized.")
        return
    await message.answer(
        await system_status_text(message.bot, price_service),
        parse_mode="HTML",
    )


@router.message(Command("pause"))
async def pause_command(message: Message):
    if authorized(message):
        await set_automation_enabled(False)
        get_settings().publishing_paused = True
        await message.answer("⏸ Autonomous publishing paused. The setting will persist across restarts.")


@router.message(Command("resume"))
async def resume_command(message: Message, publisher: TelegramPublisher, price_service: PriceService):
    if authorized(message):
        await set_automation_enabled(True)
        get_settings().publishing_paused = False
        await message.answer("▶️ Autonomous publishing resumed.")
        await publish_scheduled_content(publisher, price_service)


@router.message(Command("content_on"))
async def content_on(message: Message, publisher: TelegramPublisher, price_service: PriceService):
    if authorized(message):
        await set_automation_enabled(True)
        get_settings().publishing_paused = False
        get_settings().content_enabled = True
        await message.answer("Content engine enabled.")
        await publish_scheduled_content(publisher, price_service)


@router.message(Command("content_off"))
async def content_off(message: Message):
    if authorized(message):
        await set_automation_enabled(False)
        get_settings().publishing_paused = True
        get_settings().content_enabled = False
        await message.answer("Content engine paused.")


@router.message(Command("performance"))
async def performance_command(message: Message):
    if authorized(message):
        await message.answer(await performance_text(), parse_mode="HTML")


@router.message(Command("market"))
async def market_command(message: Message):
    if not authorized(message):
        return
    service = PriceService()
    try:
        await service.initialize()
        tick = await service.quote()
        state, age, retrieval_age = service.market_state()
        await message.answer(
            "📡 <b>Market Data</b>\n"
            f"Provider: Twelve Data\nSymbol: {service.symbol}\n"
            f"Bid/Ask: {tick.bid:.2f}/{tick.ask:.2f}\n"
            f"Mid: {tick.mid:.2f}\nTimestamp: {format_eat(tick.timestamp)}\n"
            f"State: {state} (market age {age}s; retrieval age {retrieval_age}s; "
            f"limit {get_settings().market_freshness_seconds}s)\n"
            "Timeframes: M1, M5, M15, M30, H1, H4, D1",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"📡 Market data unavailable: {safe_error(exc)}")


@router.message(Command("news_status"))
async def news_status_command(message: Message):
    if authorized(message):
        recent = await recent_content(hours=168)
        articles = [row for row in recent if row.category == "news" and row.status == "published"]
        retrieval = await get_setting("news_last_retrieval")
        status = await get_setting("news_status") or ("not_checked" if get_settings().news_api_key else "missing_credential")
        await message.answer(
            "📰 <b>News Service</b>\n"
            f"Provider: NewsAPI\nCredential: {'CONFIGURED' if get_settings().news_api_key else 'MISSING'}\n"
            f"Connection: {status}\n"
            f"Last retrieval: {retrieval or 'Not yet retrieved'}\n"
            f"Articles retrieved/processed/rejected (last cycle): "
            f"{await get_setting('news_articles_retrieved') or '0'}/"
            f"{await get_setting('news_articles_processed') or '0'}/"
            f"{await get_setting('news_articles_rejected') or '0'}\n"
            f"Visual fallback: {await get_setting('news_image_status') or 'Not yet attempted'}\n"
            f"Articles published (7d): {len(articles)}\n"
            f"Last publication: {format_eat(articles[0].published_at) if articles else 'None'}\n"
            f"Last error: {await get_setting('news_last_error') or 'None'}",
            parse_mode="HTML",
        )


@router.message(Command("calendar"))
async def calendar_command(message: Message):
    if authorized(message):
        await message.answer(await calendar_text(), parse_mode="HTML")


@router.message(Command("signals"))
async def signals_command(message: Message):
    if authorized(message):
        from app.database.models import Signal
        async with SessionLocal() as session:
            rows = list(await session.scalars(select(Signal).order_by(Signal.created_at.desc()).limit(10)))
        if not rows:
            await message.answer("🎯 No persisted signals. NO TRADE remains a valid result.")
        else:
            await message.answer(
                "🎯 <b>Recent Analytical Signals</b>\n\n" + "\n".join(
                    f"• <code>{row.id}</code> {row.direction} {row.status} — score {row.quality_score}/100"
                    for row in rows
                ),
                parse_mode="HTML",
            )


@router.message(Command("channel"))
async def channel_command(message: Message):
    if authorized(message):
        rows = await recent_content(hours=24)
        await message.answer(
            f"📢 Channel activity (24h)\nPublished: {sum(row.status == 'published' for row in rows)}\n"
            f"Failed: {sum(row.status == 'failed' for row in rows)}\n"
            f"Automation: {await automation_status(get_settings().content_enabled)}"
        )


@router.message(Command("history"))
async def history_command(message: Message):
    if authorized(message):
        await message.answer(await history_text(), parse_mode="HTML")


@router.message(Command("settings"))
async def settings_command(message: Message):
    if authorized(message):
        await message.answer(
            "⚙️ <b>System Settings</b>\n\n"
            f"Automation: {await automation_status(get_settings().content_enabled)}\n"
            f"Timezone: {get_settings().timezone}\n"
            f"Publishing policy: {get_settings().min_post_interval_minutes}-minute minimum, "
            f"maximum {get_settings().max_posts_per_hour}/hour and "
            f"{get_settings().max_posts_per_day}/rolling day.\n"
            f"Quiet hours EAT: {get_settings().quiet_hours_start:02d}:00–{get_settings().quiet_hours_end:02d}:00 "
            "(equal start/end disables quiet hours).\n"
            "Change automation with /pause or /resume.",
            parse_mode="HTML",
            reply_markup=system_menu(),
        )


@router.message(Command("restart_status"))
async def restart_status_command(message: Message):
    if authorized(message):
        await status_command(message)


@router.message(Command("logs"))
async def logs_command(message: Message):
    if authorized(message):
        error = last_error()
        await message.answer(f"📋 Latest error: {error or 'None recorded in this process.'}")


@router.callback_query()
async def callback_menu(
    callback: CallbackQuery,
    publisher: TelegramPublisher,
    price_service: PriceService,
):
    if not callback.from_user or callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("Administrator access required.", show_alert=True)
        return

    action = callback.data or ""
    await callback.answer("Working...", show_alert=False)
    if not callback.message:
        return
    message = callback.message
    settings = get_settings()

    try:
        if action == "main_menu":
            await message.edit_text(
                "<b>XAU_ScaleLab Administration</b>\nPrecision Through Analysis.",
                reply_markup=main_menu(),
                parse_mode="HTML",
            )
        elif action == "content":
            await message.edit_text(
                "<b>Channel Operations</b>\nAutonomous publishing is managed by the scheduler. Use these controls to inspect activity.",
                reply_markup=content_menu(),
                parse_mode="HTML",
            )
        elif action == "system_settings":
            await message.edit_text(
                "<b>System Controls</b>",
                reply_markup=system_menu(),
                parse_mode="HTML",
            )
        elif action in ("health", "health_status"):
            await message.answer(
                await system_status_text(callback.bot, price_service),
                parse_mode="HTML",
            )
        elif action in ("price", "publish_price"):
            service = price_service
            await service.initialize()
            tick = await service.quote()
            state, age, retrieval_age = service.market_state()
            text = (
                "📊 <b>XAU_ScaleLab | VERIFIED PRICE</b>\n\n"
                f"Instrument: XAUUSD ({service.symbol})\n"
                f"Mid: <b>{tick.mid:.2f}</b>\n"
                f"Bid: {tick.bid:.2f} | Ask: {tick.ask:.2f}\n"
                f"Spread: {tick.spread:.2f}\n"
                f"Source: Twelve Data\n"
                f"Timestamp: {format_eat(tick.timestamp)}\n"
                f"State: {state} (market age {age}s; retrieval age {retrieval_age}s; "
                f"limit {settings.market_freshness_seconds}s)\n\n"
                "XAU_ScaleLab\nPrecision Through Analysis."
            )
            if action == "publish_price":
                if state != "LIVE":
                    await message.answer(f"⚠️ Market update not published: quote state is {state} ({age}s old).")
                    return
                await publisher.text(text)
                await message.answer("✅ Verified market update published.")
            else:
                await message.answer(text, parse_mode="HTML")
        elif action in ("analyze", "report"):
            service = price_service
            await service.initialize()
            h4 = await service.candles("4h", 500)
            analysis = analyse(h4)
            result_title = "MARKET ANALYSIS" if action == "analyze" else "MARKET REPORT"
            text = (
                f"📊 <b>XAU_ScaleLab | {result_title}</b>\n\n"
                f"Bias: <b>{analysis.bias}</b>\n"
                f"Condition: {analysis.market_condition}\n"
                f"Support: {analysis.support:.2f}\n"
                f"Resistance: {analysis.resistance:.2f}\n"
                f"ATR: {analysis.atr:.2f}\n"
                f"RSI: {analysis.rsi:.1f}\n\n"
                "Evidence:\n" + ("\n".join(f"• {item}" for item in analysis.evidence) or "• Insufficient supporting evidence")
            )
            await message.answer(text, parse_mode="HTML")
        elif action in ("signals", "signal_history"):
            from app.database.models import Signal
            async with SessionLocal() as session:
                signals = list(await session.scalars(select(Signal).order_by(Signal.created_at.desc()).limit(10)))
            if signals:
                text = "🎯 <b>Recent Analytical Signals</b>\n\n" + "\n".join(
                    f"• <code>{row.id}</code> {row.direction} {row.status} — {row.quality_score}/100"
                    for row in signals
                )
            else:
                text = "🎯 <b>Signal Monitoring</b>\n\nNo persisted signals. NO TRADE remains a valid result."
            await message.answer(text, parse_mode="HTML")
        elif action in ("fetch_news", "news", "publish_news_photo"):
            if not settings.news_api_key:
                await message.answer("📰 News service unavailable: NEWS_API_KEY is not configured.")
            else:
                provider = NewsProvider(settings.news_api_key)
                articles = await provider.retrieve()
                processed = []
                for article in articles:
                    result = summarize_article(article)
                    if result:
                        processed.append(result)
                        if len(processed) >= 3:
                            break
                if not processed:
                    await message.answer("📰 No suitable verified articles were returned at this time.")
                else:
                    first = processed[0]
                    report = (
                        "📰 <b>XAU_ScaleLab | GOLD MARKET NEWS</b>\n\n"
                        f"🔴 <b>{first['headline']}</b>\n\n"
                        f"📝 {first['summary']}\n"
                        f"📊 Potential gold impact: {first['impact']}\n\n"
                        f"📰 Source: {first['publisher']}\n"
                        f"🔗 <a href=\"{first['url']}\">Read the original report</a>\n\n"
                        "XAU_ScaleLab\nPrecision Through Analysis."
                    )
                    if action in ("fetch_news", "news"):
                        await message.answer(report, parse_mode="HTML", disable_web_page_preview=True)
                    else:
                        if first.get("image_url"):
                            result = await publisher.photo(first["image_url"], report)
                            if result:
                                await message.answer("✅ News report with image published.")
                            else:
                                await message.answer("✅ News report published; image fallback was used.")
                        else:
                            await publisher.text(report)
                            await message.answer("✅ News report published without an image.")
        elif action == "calendar":
            await message.answer(await calendar_text(), parse_mode="HTML")
        elif action == "create_poll":
            poll_id = await publisher.poll(
                "What is your current gold-market outlook?",
                ["Bullish", "Bearish", "Neutral"],
            )
            await message.answer(f"✅ Native channel poll published. Poll ID: <code>{poll_id}</code>", parse_mode="HTML")
        elif action == "publish_engagement":
            text = question(int(datetime.now().timestamp()))
            await publisher.text(text)
            await message.answer("✅ Engagement question published.")
        elif action == "publish_education":
            title, body = education(int(datetime.now().timestamp()))
            text = f"📚 <b>{title}</b>\n\n{body}\n\nXAU_ScaleLab\nPrecision Through Analysis."
            await publisher.text(text)
            await message.answer("✅ Educational post published.")
        elif action == "content_history":
            await message.answer(await history_text(), parse_mode="HTML")
        elif action in ("content_pause", "pause"):
            await set_automation_enabled(False)
            settings.publishing_paused = True
            await message.answer("⏸ Autonomous publishing paused.")
        elif action in ("content_resume", "resume"):
            await set_automation_enabled(True)
            settings.publishing_paused = False
            await message.answer("▶️ Autonomous publishing resumed.")
            await publish_scheduled_content(publisher, price_service)
        elif action == "performance":
            await message.answer(await performance_text(), parse_mode="HTML")
        elif action == "history":
            await message.answer(await history_text(), parse_mode="HTML")
        elif action == "channel":
            rows = await recent_content(hours=24)
            await message.answer(
                "📢 <b>Channel Activity (24h)</b>\n\n"
                f"Published: {sum(row.status == 'published' for row in rows)}\n"
                f"Failed: {sum(row.status == 'failed' for row in rows)}\n"
                f"Automation: {await automation_status(settings.content_enabled)}\n"
                f"Last post: {format_eat(last.published_at) if (last := next((row for row in rows if row.status == 'published' and row.published_at), None)) else 'None'}",
                parse_mode="HTML",
            )
        elif action == "market_status":
            service = price_service
            try:
                await service.initialize()
                tick = await service.quote()
                state, age, retrieval_age = service.market_state()
                await message.answer(
                    "🔌 <b>Market Data Status</b>\n"
                    f"Provider: Twelve Data\nSymbol: {service.symbol}\n"
                    f"Connection: {state}\n"
                    f"Latest: {tick.mid:.2f} at {format_eat(tick.timestamp)}\n"
                    f"Market age: {age}s; retrieval age: {retrieval_age}s; "
                    f"freshness limit: {settings.market_freshness_seconds}s",
                    parse_mode="HTML",
                )
            except Exception as exc:
                set_last_error(f"Market status: {type(exc).__name__}")
                await message.answer(f"🔌 Market data status: DISCONNECTED\n{safe_error(exc)}")
        elif action == "news_status":
            retrieval = await get_setting("news_last_retrieval")
            service_status = await _recent_service_state(
                "news_status", "news_last_retrieval", 3600
            )
            await message.answer(
                "📰 <b>News Service Status</b>\n"
                f"Provider: NewsAPI\nCredential: {'CONFIGURED' if settings.news_api_key else 'MISSING'}\n"
                f"Connection: {service_status}\n"
                f"Last retrieval: {retrieval or 'Not yet retrieved'}\n"
                f"Retrieved/processed/rejected: "
                f"{await get_setting('news_articles_retrieved') or '0'}/"
                f"{await get_setting('news_articles_processed') or '0'}/"
                f"{await get_setting('news_articles_rejected') or '0'}\n"
                f"Image retrieval: {await _recent_service_state('image_retrieval_status', 'image_retrieval_last_attempt')}\n"
                f"OHLC chart: {await _recent_service_state('chart_generation_status', 'chart_generation_last_attempt')}\n"
                f"Infographic: {await _recent_service_state('infographic_generation_status', 'chart_generation_last_attempt')}\n"
                f"Selected visual: {await get_setting('news_image_status') or 'Not yet attempted'}\n"
                f"Last error: {await get_setting('news_last_error') or 'None'}",
                parse_mode="HTML",
            )
        elif action == "telegram_status":
            try:
                me = await callback.bot.get_me()
                chat = await callback.bot.get_chat(settings.channel)
                member = await callback.bot.get_chat_member(chat.id, me.id)
                can_post = member.status == "creator" or (
                    member.status == "administrator" and bool(getattr(member, "can_post_messages", False))
                )
                last_success = await get_setting("telegram_publish_last_success")
                await message.answer(
                    f"📢 <b>Telegram Publishing Status</b>\nBot: @{me.username}\n"
                    f"Channel: {chat.title or chat.username}\n"
                    f"Can publish: {'YES' if can_post else 'NO'}\n"
                    f"Last confirmed send: {format_eat(datetime.fromisoformat(last_success)) if last_success else 'None'}",
                    parse_mode="HTML",
                )
            except Exception as exc:
                set_last_error(f"Telegram publishing status: {type(exc).__name__}")
                await message.answer(f"📢 Telegram publishing status: FAILED\n{safe_error(exc)}")
        elif action == "scheduler_status":
            await message.answer(
                f"⏱ <b>Scheduler Status</b>\nStatus: {scheduler_state()}\n"
                f"Autonomous checks: every 10 minutes; minimum post interval: "
                f"{settings.min_post_interval_minutes} minutes\n"
                f"Timezone: {settings.timezone}",
                parse_mode="HTML",
            )
        elif action == "database_status":
            try:
                async with SessionLocal() as session:
                    await session.execute(text("SELECT 1"))
                database_state = "CONNECTED"
            except Exception as exc:
                database_state = "FAILED"
                set_last_error(f"Database status: {type(exc).__name__}")
            await message.answer(
                f"🗄 <b>Database Status</b>\nStatus: {database_state}\n"
                f"Driver: {settings.database_url.split(':', 1)[0]}",
                parse_mode="HTML",
            )
        elif action == "recent_errors":
            await message.answer(
                f"📋 <b>Recent Errors</b>\n{last_error() or 'No errors recorded in this process.'}",
                parse_mode="HTML",
            )
        elif action == "settings":
            await message.answer(
                f"⚙️ Automation: {await automation_status(settings.content_enabled)}\n"
                f"Timezone: {settings.timezone}\nPost limits: 30-minute minimum; 2/hour; 12/day.",
                reply_markup=system_menu(),
            )
        else:
            await message.answer(f"Unknown control: <code>{action}</code>", parse_mode="HTML")
    except Exception as exc:
        set_last_error(f"Administrator action {action}: {type(exc).__name__}")
        await message.answer(f"⚠️ Action failed: {safe_error(exc)}")
