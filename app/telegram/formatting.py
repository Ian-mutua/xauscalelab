from html import escape
from app.utils.time import format_eat


def signal_message(candidate) -> str:
    published_at = candidate.published_at or candidate.expires_at
    return (
        "🟡 <b>XAU_ScaleLab | GOLD SIGNAL</b>\n\n"
        "📊 Instrument: <b>XAUUSD</b>\n"
        f"📈 Direction: <b>{candidate.direction}</b>\n"
        f"⭐ Setup Quality: {candidate.quality_score}/100\n\n"
        f"🎯 Entry Zone: {candidate.entry_low:.2f} – {candidate.entry_high:.2f}\n"
        f"🛑 Stop Loss: {candidate.stop_loss:.2f}\n"
        f"🥇 Take Profit 1: {candidate.tp1:.2f}\n"
        f"🥇 Take Profit 2: {candidate.tp2:.2f}\n"
        f"🥇 Take Profit 3: {candidate.tp3:.2f}\n\n"
        "⏱ Timeframes: H4 / H1 / M15 / M5\n"
        f"🔎 Strategy: {escape(candidate.strategy)}\n"
        f"📌 Analysis: {escape(candidate.analysis)}\n"
        f"⚠️ Invalidation: {escape(candidate.invalidation)}\n\n"
        "This is analytical information, not an instruction or claim of executed trading.\n"
        f"🕒 Published: {format_eat(published_at)}\n"
        f"Signal ID: <code>{candidate.id}</code>\n\n"
        "XAU_ScaleLab\nPrecision Through Analysis."
    )
