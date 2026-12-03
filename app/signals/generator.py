from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from app.analysis.engine import AnalysisResult
from app.market.data_provider import MarketTick


@dataclass
class SignalCandidate:
    id: str
    direction: str
    entry_low: float
    entry_high: float
    stop_loss: float
    tp1: float
    tp2: float
    tp3: float
    strategy: str
    quality_score: int
    analysis: str
    invalidation: str
    expires_at: datetime
    published_at: datetime | None = None


def generate_signal(tick: MarketTick, analysis: AnalysisResult) -> SignalCandidate | None:
    price = tick.mid
    atr = max(analysis.atr, price * 0.001)
    evidence = " ".join(analysis.evidence)
    conflict = " ".join(analysis.conflicts)
    score = 55
    score += 15 if evidence else 0
    score += 10 if analysis.bias != "Neutral" else 0
    score -= 15 if analysis.conflicts else 0
    if analysis.market_condition in ("High-volatility", "Consolidating"):
        score -= 10
    score = max(0, min(100, score))

    if score < 75 or analysis.bias == "Neutral" or analysis.market_condition == "Consolidating":
        return None

    if analysis.bias == "Bullish":
        direction = "BUY"
        entry_low, entry_high = price - atr * 0.15, price + atr * 0.10
        stop_loss = entry_low - atr
        tp1, tp2, tp3 = entry_high + atr * 0.8, entry_high + atr * 1.6, entry_high + atr * 2.4
        invalidation = f"Acceptance below {entry_low:.2f} or conflicting M15 structure."
    else:
        direction = "SELL"
        entry_low, entry_high = price - atr * 0.10, price + atr * 0.15
        stop_loss = entry_high + atr
        tp1, tp2, tp3 = entry_low - atr * 0.8, entry_low - atr * 1.6, entry_low - atr * 2.4
        invalidation = f"Acceptance above {entry_high:.2f} or conflicting M15 structure."

    return SignalCandidate(
        str(uuid4()), direction, round(entry_low, 2), round(entry_high, 2),
        round(stop_loss, 2), round(tp1, 2), round(tp2, 2), round(tp3, 2),
        "Trend Continuation", score,
        f"{evidence or 'Measured directional evidence.'} {conflict}".strip(),
        invalidation, datetime.now(timezone.utc) + timedelta(hours=24),
    )
