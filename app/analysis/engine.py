from dataclasses import dataclass
import pandas as pd
from app.analysis.indicators import ema, rsi, atr, bollinger_bands
from app.market.data_provider import Candle


@dataclass
class AnalysisResult:
    bias: str
    market_condition: str
    support: float
    resistance: float
    atr: float
    rsi: float
    ema_9: float
    ema_21: float
    ema_50: float
    ema_200: float
    evidence: list[str]
    conflicts: list[str]


def frame(candles: list[Candle]) -> pd.DataFrame:
    return pd.DataFrame([{
        "timestamp": c.timestamp, "open": c.open, "high": c.high,
        "low": c.low, "close": c.close, "volume": c.volume
    } for c in candles])


def analyse(candles: list[Candle]) -> AnalysisResult:
    if len(candles) < 30:
        raise RuntimeError("Insufficient candle history for analysis")
    data = frame(candles)
    closes = data["close"]
    e9, e21, e50, e200 = ema(closes, 9), ema(closes, 21), ema(closes, 50), ema(closes, 200)
    rs = rsi(closes).iloc[-1]
    av = atr(data).iloc[-1]
    middle, upper, lower = bollinger_bands(closes)
    support = data["low"].tail(50).min()
    resistance = data["high"].tail(50).max()
    current = float(closes.iloc[-1])
    evidence, conflicts = [], []

    if len(data) >= 200:
        if e9.iloc[-1] > e21.iloc[-1] > e50.iloc[-1] > e200.iloc[-1]:
            evidence.append("EMA stack is bullish across the tested horizon")
            bias = "Bullish"
        elif e9.iloc[-1] < e21.iloc[-1] < e50.iloc[-1] < e200.iloc[-1]:
            evidence.append("EMA stack is bearish across the tested horizon")
            bias = "Bearish"
        else:
            conflicts.append("EMA structure is mixed")
            bias = "Neutral"
    else:
        if e9.iloc[-1] > e21.iloc[-1] > e50.iloc[-1]:
            bias = "Bullish"
            evidence.append("Short- and medium-term EMAs are aligned bullish")
        elif e9.iloc[-1] < e21.iloc[-1] < e50.iloc[-1]:
            bias = "Bearish"
            evidence.append("Short- and medium-term EMAs are aligned bearish")
        else:
            bias = "Neutral"
            conflicts.append("EMA structure is mixed")

    if rs > 70:
        conflicts.append("RSI is overbought")
    elif rs < 30:
        conflicts.append("RSI is oversold")
    elif 45 <= rs <= 55:
        evidence.append("RSI is near neutral momentum")

    recent_range = resistance - support
    if recent_range <= av * 2:
        condition = "Consolidating"
    elif av / current > 0.006:
        condition = "High-volatility"
    else:
        condition = "Low-volatility"

    return AnalysisResult(
        bias, condition, float(support), float(resistance), float(av),
        float(rs), float(e9.iloc[-1]), float(e21.iloc[-1]),
        float(e50.iloc[-1]), float(e200.iloc[-1]), evidence, conflicts,
    )
