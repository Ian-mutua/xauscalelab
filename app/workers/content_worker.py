from __future__ import annotations

import hashlib
import logging
import random
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from html import escape
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.analysis.engine import analyse
from app.config import get_settings
from app.content.engine import (
    EDUCATION,
    FACTS,
    JOKES,
    QUESTIONS,
    QUOTES,
    education,
    fact,
    greeting,
    joke,
    question,
    quote,
)
from app.database.connection import SessionLocal
from app.database.models import ContentHistory, Poll, Signal, SignalEvent
from app.market.price_service import PriceService
from app.media.chart_generator import xauusd_context_chart
from app.media.news_infographic import news_infographic
from app.news.image_provider import EditorialImageProvider
from app.news.calendar_provider import FinnhubCalendarProvider
from app.news.providers import NewsProvider
from app.news.summarizer import summarize_article
from app.services.runtime_settings import automation_enabled, increment_setting, set_setting
from app.signals.generator import SignalCandidate, generate_signal
from app.signals.lifecycle import next_signal_state
from app.telegram.publisher import TelegramPublisher
from app.utils.time import format_eat


logger = logging.getLogger("xau_scalelab.content")


@dataclass(frozen=True)
class ContentCandidate:
    category: str
    title: str
    text: str
    identity: str
    weight: int = 1
    source_url: str | None = None
    image_url: str | None = None
    poll_question: str | None = None
    poll_options: list[str] | None = None
    image_bytes: bytes | None = None
    image_source: str | None = None
    visual_query: str | None = None
    visual_summary: str | None = None
    visual_publisher: str | None = None
    visual_published_at: str | None = None
    signal_candidate: SignalCandidate | None = None
    signal_update_id: str | None = None
    signal_update_state: str | None = None
    signal_update_price: float | None = None
    signal_reference_price: float | None = None


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def canonical_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"), "", ""))


def fingerprint(category: str, identity: str) -> str:
    material = f"{category}:{normalize(identity)}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


async def _published_rows(since: datetime) -> list[ContentHistory]:
    async with SessionLocal() as session:
        result = await session.scalars(
            select(ContentHistory)
            .where(ContentHistory.published_at.is_not(None), ContentHistory.published_at >= since)
            .order_by(ContentHistory.published_at.desc())
            .limit(250)
        )
        rows = list(result)
    for row in rows:
        if row.published_at is not None:
            row.published_at = _as_utc(row.published_at)
    return rows


async def _candidate_exists(candidate: ContentCandidate) -> bool:
    content_hash = fingerprint(candidate.category, candidate.identity)
    async with SessionLocal() as session:
        result = await session.scalar(
            select(ContentHistory.id).where(
                (ContentHistory.fingerprint == content_hash)
                | (
                    candidate.source_url is not None
                    and ContentHistory.source_url == candidate.source_url
                ),
                ContentHistory.status != "failed",
            ).limit(1)
        )
        return result is not None


async def _reserve(candidate: ContentCandidate) -> int | None:
    content_hash = fingerprint(candidate.category, candidate.identity)
    row = ContentHistory(
        content_id=fingerprint("id", f"{candidate.category}:{candidate.identity}"),
        category=candidate.category,
        title=candidate.title,
        fingerprint=content_hash,
        message_text=candidate.text,
        source_url=candidate.source_url,
        image_source=candidate.image_source or candidate.image_url,
        poll_question=candidate.poll_question,
        poll_options=candidate.poll_options,
        signal_id=(
            candidate.signal_candidate.id
            if candidate.signal_candidate
            else candidate.signal_update_id
        ),
        status="queued",
    )
    try:
        async with SessionLocal.begin() as session:
            existing = await session.scalar(
                select(ContentHistory).where(ContentHistory.fingerprint == content_hash)
            )
            if existing:
                if existing.status != "failed":
                    return None
                existing.status = "queued"
                existing.created_at = datetime.now(timezone.utc)
                existing.message_text = candidate.text
                existing.source_url = candidate.source_url
                existing.image_source = candidate.image_source or candidate.image_url
                existing.poll_question = candidate.poll_question
                existing.poll_options = candidate.poll_options
                existing.signal_id = row.signal_id
                return existing.id
            session.add(row)
            await session.flush()
            return row.id
    except IntegrityError:
        return None


async def _publish_candidate(
    candidate: ContentCandidate,
    publisher: TelegramPublisher,
) -> bool:
    row_id = await _reserve(candidate)
    if row_id is None:
        return False
    await set_setting("telegram_publish_last_attempt", datetime.now(timezone.utc).isoformat())
    try:
        if candidate.poll_question and candidate.poll_options:
            telegram_id = await publisher.poll(candidate.poll_question, candidate.poll_options)
        elif candidate.image_bytes:
            telegram_id = await publisher.photo_bytes(candidate.image_bytes, candidate.text)
        elif candidate.image_url:
            telegram_id = await publisher.photo(candidate.image_url, candidate.text)
        else:
            telegram_id = await publisher.text(candidate.text)
        if not telegram_id:
            raise RuntimeError("Telegram publisher did not confirm delivery")
    except Exception as exc:
        async with SessionLocal.begin() as session:
            row = await session.get(ContentHistory, row_id)
            if row:
                row.status = "failed"
        await set_setting("telegram_publish_status", f"failed:{type(exc).__name__}")
        logger.exception("Content publication failed (%s): %s", candidate.category, exc)
        return False

    async with SessionLocal.begin() as session:
        row = await session.get(ContentHistory, row_id)
        if row:
            row.status = "published"
            row.published_at = datetime.now(timezone.utc)
            if isinstance(telegram_id, int):
                row.telegram_message_id = telegram_id
            if (candidate.image_url or candidate.image_bytes) and not publisher.last_photo_succeeded:
                row.image_source = None
            if candidate.poll_question and candidate.poll_options and isinstance(telegram_id, str):
                session.add(Poll(
                    poll_id=telegram_id,
                    question=candidate.poll_question,
                    options=candidate.poll_options,
                ))
            if candidate.signal_candidate:
                signal = candidate.signal_candidate
                session.add(Signal(
                    id=signal.id,
                    direction=signal.direction,
                    status="PUBLISHED",
                    entry_low=signal.entry_low,
                    entry_high=signal.entry_high,
                    stop_loss=signal.stop_loss,
                    tp1=signal.tp1,
                    tp2=signal.tp2,
                    tp3=signal.tp3,
                    strategy=signal.strategy,
                    quality_score=signal.quality_score,
                    analysis=signal.analysis,
                    invalidation=signal.invalidation,
                    telegram_message_id=telegram_id if isinstance(telegram_id, int) else None,
                    published_at=datetime.now(timezone.utc),
                    expires_at=signal.expires_at,
                ))
                session.add(SignalEvent(
                    signal_id=signal.id,
                    state="PUBLISHED",
                    price=candidate.signal_reference_price,
                    details="Signal generated from verified XAUUSD analysis and published to Telegram.",
                ))
            elif candidate.signal_update_id and candidate.signal_update_state:
                signal = await session.get(Signal, candidate.signal_update_id)
                if signal:
                    signal.status = candidate.signal_update_state
                    session.add(SignalEvent(
                        signal_id=signal.id,
                        state=candidate.signal_update_state,
                        price=candidate.signal_update_price,
                        details="State changed after a fresh XAUUSD quote.",
                    ))
    if candidate.image_bytes or candidate.image_url:
        await set_setting(
            "news_image_status",
            "photo_delivered" if publisher.last_photo_succeeded else "text_delivered_after_photo_failure",
        )
    await set_setting("telegram_publish_status", "published")
    await set_setting("telegram_publish_last_success", datetime.now(timezone.utc).isoformat())
    logger.info("Published autonomous content category=%s title=%s", candidate.category, candidate.title)
    return True


async def _eligible_news(settings) -> list[ContentCandidate]:
    if not settings.news_api_key:
        await set_setting("news_status", "missing_credential")
        return []
    try:
        articles = await NewsProvider(settings.news_api_key).retrieve()
    except Exception as exc:
        await set_setting("news_status", f"failed:{type(exc).__name__}")
        await set_setting("news_last_error", type(exc).__name__)
        logger.warning("News retrieval unavailable; other content remains eligible: %s", type(exc).__name__)
        return []

    await set_setting("news_status", "connected")
    await set_setting("news_last_retrieval", datetime.now(timezone.utc).isoformat())
    await set_setting("news_last_error", "")
    await set_setting("news_articles_retrieved", str(len(articles)))
    candidates = []
    accepted_terms = ("gold", "xauusd", "precious metal", "federal reserve", "fed ", "usd", "dollar",
                      "treasury yield", "inflation", "cpi", "pce", "nonfarm", "central bank",
                      "interest rate", "geopolitical")
    for article in articles:
        item = summarize_article(article)
        if not item:
            continue
        if not item["url"].startswith("https://"):
            continue
        if not any(term in normalize(item["headline"] + " " + item["summary"]) for term in accepted_terms):
            continue
        identity_url = canonical_url(item["url"])
        text = (
            "📰 <b>XAU_ScaleLab | GOLD MARKET NEWS</b>\n\n"
            f"🔴 <b>{escape(item['headline'])}</b>\n\n"
            f"📝 <b>What happened?</b>\n{escape(item['summary'][:260])}\n\n"
            f"🥇 <b>Potential gold context:</b> {escape(item['impact'])}. "
            "Market implications are conditional and may change as new information emerges.\n\n"
            f"📰 Source: {escape(item['publisher'])}\n"
            f"🕒 Article timestamp: {escape(str(item.get('published_at') or 'Not provided by source'))}\n"
            f"🔗 <a href=\"{escape(item['url'], quote=True)}\">Read the original report</a>\n\n"
            "XAU_ScaleLab\nPrecision Through Analysis."
        )
        candidates.append(ContentCandidate(
            "news",
            item["headline"],
            text,
            f"{identity_url}:{normalize(item['headline'])}",
            weight=7,
            source_url=identity_url,
            visual_query=item["headline"],
            visual_summary=item["summary"],
            visual_publisher=item["publisher"],
            visual_published_at=item.get("published_at"),
        ))
    await set_setting("news_articles_processed", str(len(candidates)))
    await set_setting("news_articles_rejected", str(max(0, len(articles) - len(candidates))))
    return candidates


async def _eligible_calendar(settings) -> list[ContentCandidate]:
    if not settings.economic_calendar_api_key:
        await set_setting("calendar_status", "missing_credential")
        return []
    try:
        events = await FinnhubCalendarProvider(settings.economic_calendar_api_key).retrieve()
    except Exception as exc:
        await set_setting("calendar_status", f"failed:{type(exc).__name__}")
        await set_setting("calendar_last_error", type(exc).__name__)
        logger.warning("Economic calendar unavailable; other content remains eligible: %s", type(exc).__name__)
        return []

    await set_setting("calendar_status", "connected")
    await set_setting("calendar_last_retrieval", datetime.now(timezone.utc).isoformat())
    await set_setting("calendar_events_retrieved", str(len(events)))
    await set_setting("calendar_last_error", "")
    candidates = []
    for event in events:
        values = [f"Impact: {event.impact}", f"Scheduled: {format_eat(event.scheduled_at)}"]
        if event.estimate is not None:
            values.append(f"Estimate: {escape(event.estimate)}")
        if event.previous is not None:
            values.append(f"Previous: {escape(event.previous)}")
        text = (
            "📅 <b>XAU_ScaleLab | VERIFIED ECONOMIC CALENDAR</b>\n\n"
            f"<b>{escape(event.event)}</b>\n"
            f"Country: {escape(event.country)}\n"
            + "\n".join(values)
            + "\n\nSource: Finnhub Economic Calendar. Values are provider-reported; "
            "no market reaction is predicted."
        )
        identity = f"{event.country}:{event.scheduled_at.isoformat()}:{normalize(event.event)}"
        candidates.append(ContentCandidate(
            "calendar",
            event.event,
            text,
            identity,
            weight=6 if event.impact == "High" else 4,
        ))
    return candidates


async def _prepare_news_visual(
    candidate: ContentCandidate,
    price_service: PriceService,
) -> ContentCandidate:
    if candidate.category != "news":
        return candidate

    await set_setting("image_retrieval_last_attempt", datetime.now(timezone.utc).isoformat())
    await set_setting("chart_generation_last_attempt", datetime.now(timezone.utc).isoformat())
    try:
        editorial = await EditorialImageProvider().find_relevant_image(candidate.visual_query or candidate.title)
        if editorial:
            image_bytes, attribution = editorial
            await set_setting("image_retrieval_status", "licensed_relevant_image_found")
            await set_setting("news_image_status", "licensed_relevant_image")
            await set_setting("image_retrieval_last_error", "")
            return replace(
                candidate,
                text=candidate.text + f"\n\n🖼 Illustrative image credit: {escape(attribution[:300])}",
                image_bytes=image_bytes,
                image_source=attribution,
            )
        await set_setting("image_retrieval_status", "available_no_relevant_image")
        await set_setting("image_retrieval_last_error", "")
    except Exception as exc:
        await set_setting("image_retrieval_status", f"failed:{type(exc).__name__}")
        await set_setting("image_retrieval_last_error", type(exc).__name__)
        logger.warning("Licensed editorial image retrieval failed (%s)", type(exc).__name__)

    try:
        chart = await xauusd_context_chart(price_service)
        await set_setting("chart_generation_status", "generated_from_verified_ohlc")
        await set_setting("chart_generation_last_error", "")
        await set_setting("news_image_status", "generated_xauusd_ohlc_chart")
        return replace(
            candidate,
            text=candidate.text + (
                "\n\n📊 Attached visual: XAUUSD chart generated from verified hourly OHLC data; "
                "it is market context, not a depiction of the reported event."
            ),
            image_bytes=chart,
            image_source="Generated XAUUSD 1-hour OHLC context chart (Twelve Data)",
        )
    except Exception as exc:
        await set_setting("chart_generation_status", f"failed:{type(exc).__name__}")
        await set_setting("chart_generation_last_error", type(exc).__name__)
        logger.warning("Verified XAUUSD chart generation failed (%s)", type(exc).__name__)

    try:
        infographic = news_infographic(
            candidate.title,
            candidate.visual_summary or "Read the source report for details.",
            candidate.visual_publisher or "Verified source",
            candidate.visual_published_at,
        )
        await set_setting("infographic_generation_status", "generated_from_source_attributed_news")
        await set_setting("news_image_status", "source_attributed_news_infographic")
        return replace(
            candidate,
            text=candidate.text + (
                "\n\n🖼 Attached visual: source-attributed news brief; no unverified market data is shown."
            ),
            image_bytes=infographic,
            image_source="Generated source-attributed news infographic",
        )
    except Exception as exc:
        await set_setting("infographic_generation_status", f"failed:{type(exc).__name__}")
        await set_setting("news_image_status", "text_only_visual_generation_unavailable")
        logger.warning("News infographic generation failed (%s)", type(exc).__name__)
        return candidate


async def _eligible_candidates(price_service: PriceService) -> list[ContentCandidate]:
    settings = get_settings()
    now = datetime.now(ZoneInfo(settings.timezone))
    candidates: list[ContentCandidate] = []

    try:
        tick = await price_service.quote()
        fresh, age = price_service.freshness()
        market_state, _, _ = price_service.market_state()
        if fresh:
            identity = f"{tick.symbol}:{tick.mid:.2f}:{tick.timestamp.isoformat()}"
            candidates.append(ContentCandidate(
                "market",
                "Verified XAUUSD market observation",
                (
                    "📊 <b>XAU_ScaleLab | GOLD MARKET UPDATE</b>\n\n"
                    f"XAUUSD: <b>{tick.mid:.2f}</b>\n"
                    f"Bid: {tick.bid:.2f} | Ask: {tick.ask:.2f} | Spread: {tick.spread:.2f}\n"
                    f"Provider: {escape(tick.provider)} | Symbol: {escape(tick.symbol)}\n"
                    f"Market time: {format_eat(tick.timestamp)} (age {age}s)\n\n"
                    "This is a market observation, not an instruction to trade.\n"
                    "XAU_ScaleLab | Precision Through Analysis."
                ),
                identity,
                weight=4,
            ))
            candidates.extend(await _eligible_signal_candidates(tick, price_service))
        else:
            await set_setting("signal_status", "market_not_fresh")
            logger.warning("Skipping market post because quote state is %s (%ss old)", market_state, age)
    except Exception as exc:
        logger.warning("Market update unavailable; other content remains eligible: %s", type(exc).__name__)

    candidates.extend(await _eligible_news(settings))
    candidates.extend(await _eligible_calendar(settings))

    items = [
        ("education", title, f"📚 <b>{title}</b>\n\n{body}\n\nXAU_ScaleLab\nPrecision Through Analysis.", f"{title}:{body}", 3)
        for title, body in EDUCATION
    ]
    items += [
        ("question", f"Community question {index + 1}", f"💬 {text}", text, 2)
        for index, text in enumerate(QUESTIONS)
    ]
    items += [
        ("quote", "Trading reflection", quote(index), value, 1)
        for index, value in enumerate(QUOTES)
    ]
    items += [
        ("joke", "Market humor", joke(index), value, 1)
        for index, value in enumerate(JOKES)
    ]
    items += [
        ("fact", title, f"🟡 <b>Gold market fact: {title}</b>\n\n{body}", f"{title}:{body}", 1)
        for title, body in FACTS
    ]
    for category, title, text, identity, weight in items:
        candidates.append(ContentCandidate(category, title, text, identity, weight=weight))

    # Greetings are dated and varied; history still prevents the same text reappearing.
    greeting_text = greeting(now, now.timetuple().tm_yday % 4)
    candidates.append(ContentCandidate(
        "greeting",
        "Session greeting",
        f"{greeting_text}\n\nXAU_ScaleLab | Precision Through Analysis.",
        f"{now.date().isoformat()}:{greeting_text}",
        weight=1,
    ))
    return candidates


async def _poll_candidates() -> list[ContentCandidate]:
    questions = [
        ("What is your current XAUUSD outlook?", ["Bullish", "Bearish", "Neutral"]),
        ("Which topic should we explain next?", ["Market structure", "Risk management", "Economic news"]),
        ("Which session do you follow most closely?", ["Asia", "London", "New York"]),
        ("What do you prioritize before a setup?", ["Trend context", "Invalidation level", "Risk size"]),
    ]
    return [
        ContentCandidate(
            "poll",
            poll_question,
            f"🗳 <b>{escape(poll_question)}</b>",
            f"{normalize(poll_question)}:{'|'.join(normalize(option) for option in options)}",
            weight=1,
            poll_question=poll_question,
            poll_options=options,
        )
        for poll_question, options in questions
    ]


async def _eligible_signal_candidates(
    tick,
    price_service: PriceService,
) -> list[ContentCandidate]:
    candidates: list[ContentCandidate] = []
    try:
        candles = await price_service.candles("4h", 250)
        analysis = analyse(candles)
        signal = generate_signal(tick, analysis)
        await set_setting("signal_last_analysis", datetime.now(timezone.utc).isoformat())
        if signal:
            identity = (
                f"{signal.direction}:{signal.entry_low:.2f}:{signal.entry_high:.2f}:"
                f"{signal.stop_loss:.2f}:{signal.tp1:.2f}:{signal.tp2:.2f}:{signal.tp3:.2f}"
            )
            text = (
                "🎯 <b>XAU_ScaleLab | ANALYTICAL SIGNAL</b>\n\n"
                f"Direction: <b>{signal.direction}</b>\n"
                f"Entry zone: {signal.entry_low:.2f}–{signal.entry_high:.2f}\n"
                f"Invalidation / stop: {signal.stop_loss:.2f}\n"
                f"Targets: {signal.tp1:.2f} | {signal.tp2:.2f} | {signal.tp3:.2f}\n"
                f"Quality score: {signal.quality_score}/100\n"
                f"Analysis: {escape(signal.analysis)}\n"
                f"Invalidation: {escape(signal.invalidation)}\n"
                f"Market reference: {tick.mid:.2f} at {format_eat(tick.timestamp)}\n\n"
                "Analytical scenario only; not personalized financial advice or an execution instruction."
            )
            candidates.append(ContentCandidate(
                "signal",
                f"{signal.direction} XAUUSD analytical setup",
                text,
                identity,
                weight=7,
                signal_candidate=signal,
                signal_reference_price=tick.mid,
            ))
            await set_setting("signal_status", "eligible_signal_found")
        else:
            await set_setting("signal_status", "no_trade_conditions_met")
        await set_setting("signal_last_check", datetime.now(timezone.utc).isoformat())
    except Exception as exc:
        await set_setting("signal_status", f"failed:{type(exc).__name__}")
        await set_setting("signal_last_check", datetime.now(timezone.utc).isoformat())
        logger.warning("Signal analysis unavailable; other content remains eligible: %s", type(exc).__name__)

    active_states = ("PUBLISHED", "ENTRY REACHED", "ACTIVE PRICE TRACKING", "TP1 HIT", "TP2 HIT")
    async with SessionLocal() as session:
        signals = list(await session.scalars(
            select(Signal).where(Signal.status.in_(active_states)).order_by(Signal.created_at.asc())
        ))
    now = datetime.now(timezone.utc)
    for signal in signals:
        expires_at = _as_utc(signal.expires_at) if signal.expires_at else None
        if expires_at and now >= expires_at:
            state = "EXPIRED"
        else:
            state, _ = next_signal_state(
                signal.status,
                signal.direction,
                signal.entry_low,
                signal.entry_high,
                signal.tp1,
                signal.tp2,
                signal.tp3,
                signal.stop_loss,
                tick,
            )
        if state == signal.status:
            continue
        candidates.append(ContentCandidate(
            "signal_update",
            f"{signal.direction} signal update: {state}",
            (
                f"🔔 <b>XAU_ScaleLab | SIGNAL UPDATE</b>\n\n"
                f"Signal: {escape(signal.direction)} XAUUSD\n"
                f"New state: <b>{escape(state)}</b>\n"
                f"Observed price: {tick.mid:.2f} at {format_eat(tick.timestamp)}\n\n"
                "Status is based on a fresh provider quote. Verify independently; "
                "this is not an execution instruction."
            ),
            f"{signal.id}:{state}",
            weight=10,
            signal_update_id=signal.id,
            signal_update_state=state,
            signal_update_price=tick.mid,
        ))
    return candidates


async def publish_scheduled_content(
    publisher: TelegramPublisher,
    price_service: PriceService,
    index: int | None = None,
) -> int | None:
    settings = get_settings()
    await set_setting("content_selection_last_attempt", datetime.now(timezone.utc).isoformat())
    await set_setting("content_selection_status", "running")
    enabled = await automation_enabled(
        default=settings.content_enabled and not settings.publishing_paused
    )
    if not enabled:
        await set_setting("content_selection_status", "paused")
        return None

    now = datetime.now(timezone.utc)
    local_now = datetime.now(ZoneInfo(settings.timezone))
    quiet_start, quiet_end = settings.quiet_hours_start, settings.quiet_hours_end
    in_quiet_hours = False if quiet_start == quiet_end else (
        quiet_start <= local_now.hour < quiet_end
        if quiet_start < quiet_end
        else local_now.hour >= quiet_start or local_now.hour < quiet_end
    )
    if in_quiet_hours:
        await set_setting("content_selection_status", "deferred:quiet_hours")
        return None
    history = await _published_rows(now - timedelta(hours=24))
    if history:
        most_recent = history[0].published_at
        minimum_gap = timedelta(minutes=settings.min_post_interval_minutes)
        if most_recent and (now - most_recent).total_seconds() < minimum_gap.total_seconds():
            await set_setting("content_selection_status", "deferred:minimum_post_interval")
            return None
    if len(history) >= settings.max_posts_per_day:
        logger.info("Daily autonomous publishing limit reached")
        await set_setting("content_selection_status", "deferred:daily_limit")
        return None
    last_hour = [item for item in history if item.published_at and now - item.published_at < timedelta(hours=1)]
    if len(last_hour) >= settings.max_posts_per_hour:
        await set_setting("content_selection_status", "deferred:hourly_limit")
        return None
    category_counts: dict[str, int] = {}
    for item in history:
        category_counts[item.category] = category_counts.get(item.category, 0) + 1

    candidates = await _eligible_candidates(price_service)
    candidates.extend(await _poll_candidates())
    recent_category = history[0].category if history else None
    category_daily_limits = {
        "news": 5,
        "market": 4,
        "calendar": 2,
        "signal": 2,
        "signal_update": 6,
        "education": 2,
        "question": 2,
        "poll": 1,
        "quote": 1,
        "joke": 1,
        "fact": 2,
        "greeting": 1,
    }
    eligible = []
    duplicate_count = 0
    for candidate in candidates:
        if category_counts.get(candidate.category, 0) >= category_daily_limits.get(candidate.category, 2):
            continue
        if candidate.category == recent_category:
            continue
        if await _candidate_exists(candidate):
            duplicate_count += 1
            continue
        eligible.append(candidate)
    if duplicate_count:
        await increment_setting("duplicate_prevented_count", duplicate_count)
    candidates = eligible
    if not candidates:
        logger.info("No new content passed history and quality checks")
        await set_setting("content_selection_status", "idle:no_eligible_content")
        return None

    selected = random.choices(candidates, weights=[candidate.weight for candidate in candidates], k=1)[0]
    await set_setting("content_selection_activity", selected.category)
    await set_setting("content_selection_status", f"selected:{selected.category}")
    selected = await _prepare_news_visual(selected, price_service)
    sent = await _publish_candidate(selected, publisher)
    await set_setting(
        "content_selection_status",
        f"{'published' if sent else 'publication_failed'}:{selected.category}",
    )
    return 1 if sent else None
