from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol


@dataclass
class MarketTick:
    symbol: str
    bid: float
    ask: float
    mid: float
    spread: float
    timestamp: datetime
    provider: str
    retrieved_at: datetime | None = None
    delayed: bool = False


@dataclass
class Candle:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


class MarketDataProvider(Protocol):
    async def get_quote(self, symbol: str) -> MarketTick: ...
    async def get_candles(self, symbol: str, interval: str, outputsize: int = 500) -> list[Candle]: ...
