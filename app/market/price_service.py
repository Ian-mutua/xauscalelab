from __future__ import annotations
from datetime import datetime, timezone
from app.config import get_settings
from app.market.twelvedata_provider import TwelveDataProvider


class PriceService:
    def __init__(self):
        settings = get_settings()
        self.provider = TwelveDataProvider(settings.twelve_data_api_key)
        self.symbol = "XAUUSD"
        self.last_tick = None
        self.last_error = None

    async def initialize(self) -> None:
        if not get_settings().twelve_data_api_key:
            raise RuntimeError("TWELVE_DATA_API_KEY is missing")
        for symbol in ("XAUUSD", "XAU/USD", "XAUUSDm", "XAUUSD.a"):
            try:
                tick = await self.provider.get_quote(symbol)
                self.symbol = symbol
                self.last_tick = tick
                return
            except Exception as exc:
                self.last_error = type(exc).__name__
        raise RuntimeError(f"No supported XAUUSD symbol resolved: {self.last_error}")

    async def quote(self):
        if not self.last_tick:
            await self.initialize()
        tick = await self.provider.get_quote(self.symbol)
        self.last_tick = tick
        return tick

    async def candles(self, interval: str, outputsize: int = 500):
        return await self.provider.get_candles(self.symbol, interval, outputsize)

    def freshness(self) -> tuple[bool, int]:
        if not self.last_tick:
            return False, -1
        if self.last_tick.timestamp.tzinfo is None or self.last_tick.timestamp.utcoffset() is None:
            return False, -1
        now = datetime.now(timezone.utc)
        age = int((now - self.last_tick.timestamp.astimezone(timezone.utc)).total_seconds())
        return self.market_state()[0] == "LIVE", age

    def market_state(self) -> tuple[str, int, int]:
        if not self.last_tick:
            return "UNAVAILABLE", -1, -1
        timestamp = self.last_tick.timestamp
        retrieved_at = self.last_tick.retrieved_at
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            return "INVALID TIMESTAMP", -1, -1
        now = datetime.now(timezone.utc)
        age_seconds = (now - timestamp.astimezone(timezone.utc)).total_seconds()
        age = int(age_seconds)
        if age_seconds < 0:
            return "FUTURE TIMESTAMP", age, -1
        retrieval_age_seconds = None
        retrieval_age = -1
        if retrieved_at is not None:
            if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
                return "INVALID RETRIEVAL TIMESTAMP", age, -1
            retrieval_age_seconds = (now - retrieved_at.astimezone(timezone.utc)).total_seconds()
            retrieval_age = int(retrieval_age_seconds)
            if retrieval_age_seconds < 0:
                return "FUTURE RETRIEVAL", age, retrieval_age

        threshold = get_settings().market_freshness_seconds
        states = []
        if self.last_tick.delayed:
            states.append("DELAYED")
        if retrieval_age_seconds is None or retrieval_age_seconds > threshold:
            states.append("CACHED")
        if age_seconds > threshold:
            states.append("STALE")
        if not states:
            states.append("LIVE")
        return " + ".join(states), age, retrieval_age
