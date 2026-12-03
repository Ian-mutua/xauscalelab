from datetime import datetime, timezone
import math
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import httpx
from app.market.data_provider import MarketTick, Candle


class TwelveDataProvider:
    base_url = "https://api.twelvedata.com"

    def __init__(self, api_key: str):
        self.api_key = api_key

    @staticmethod
    def _timestamp(value, fallback_timezone: str | None = None) -> datetime:
        if value in (None, ""):
            raise RuntimeError("Provider response did not include a market timestamp")
        try:
            if isinstance(value, (int, float)) or str(value).strip().isdigit():
                timestamp = datetime.fromtimestamp(float(value), tz=timezone.utc)
            else:
                timestamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    if not fallback_timezone:
                        raise RuntimeError("Provider returned a timestamp without timezone metadata")
                    try:
                        timestamp = timestamp.replace(tzinfo=ZoneInfo(fallback_timezone))
                    except ZoneInfoNotFoundError as exc:
                        raise RuntimeError("Provider returned an unknown exchange timezone") from exc
            return timestamp.astimezone(timezone.utc)
        except (OverflowError, OSError, TypeError, ValueError) as exc:
            raise RuntimeError("Provider returned an invalid market timestamp") from exc

    async def get_quote(self, symbol: str) -> MarketTick:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(
                f"{self.base_url}/quote",
                params={"symbol": symbol, "apikey": self.api_key},
            )
            response.raise_for_status()
            data = response.json()
        if data.get("status") == "error" or "close" not in data:
            raise RuntimeError(data.get("message", "Twelve Data quote unavailable"))
        price = float(data["close"])
        bid = float(data.get("bid") or price)
        ask = float(data.get("ask") or price)
        if not all(math.isfinite(value) and value > 0 for value in (price, bid, ask)):
            raise RuntimeError("Provider quote contained an invalid price")
        if ask < bid:
            raise RuntimeError("Provider quote ask was below bid")
        raw_timestamp = data.get("last_quote_at")
        if raw_timestamp in (None, ""):
            raw_timestamp = data.get("timestamp")
        if raw_timestamp in (None, ""):
            raw_timestamp = data.get("datetime")
        timestamp = self._timestamp(raw_timestamp, data.get("exchange_timezone") or data.get("timezone"))
        now = datetime.now(timezone.utc)
        if timestamp > now:
            raise RuntimeError("Provider quote timestamp is in the future")
        return MarketTick(
            symbol,
            bid,
            ask,
            (bid + ask) / 2,
            ask - bid,
            timestamp,
            "twelvedata",
            retrieved_at=now,
            delayed=data.get("is_delayed") is True
            or str(data.get("is_delayed", "")).casefold() in ("true", "1", "yes"),
        )

    async def get_candles(self, symbol: str, interval: str, outputsize: int = 500) -> list[Candle]:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(
                f"{self.base_url}/time_series",
                params={
                    "symbol": symbol,
                    "interval": interval,
                    "outputsize": outputsize,
                    "apikey": self.api_key,
                    "format": "JSON",
                    "timezone": "UTC",
                },
            )
            response.raise_for_status()
            data = response.json()
        if data.get("status") == "error":
            raise RuntimeError(data.get("message", "Twelve Data candles unavailable"))
        candles = []
        for row in reversed(data.get("values", [])):
            timestamp = self._timestamp(row.get("datetime"), "UTC")
            values = [float(row[key]) for key in ("open", "high", "low", "close")]
            if not all(math.isfinite(value) and value > 0 for value in values):
                raise RuntimeError("Provider candle contained an invalid OHLC value")
            open_price, high, low, close = values
            if high < max(open_price, close) or low > min(open_price, close) or high < low:
                raise RuntimeError("Provider candle contained inconsistent OHLC values")
            if timestamp > datetime.now(timezone.utc):
                raise RuntimeError("Provider candle timestamp is in the future")
            candles.append(Candle(
                timestamp,
                open_price,
                high,
                low,
                close,
                float(row["volume"]) if row.get("volume") not in (None, "") else None,
            ))
        if not candles:
            raise RuntimeError("No XAUUSD candle data returned")
        if any(left.timestamp >= right.timestamp for left, right in zip(candles, candles[1:])):
            raise RuntimeError("Provider candles are not in strictly ascending timestamp order")
        return candles
