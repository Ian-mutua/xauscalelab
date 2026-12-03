import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.market.data_provider import MarketTick
from app.market.price_service import PriceService
from app.market.twelvedata_provider import TwelveDataProvider
from app.news.providers import NewsProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeAsyncClient:
    def __init__(self, response, calls):
        self.response = response
        self.calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False

    async def get(self, url, *, params, headers=None):
        self.calls.append({"url": url, "params": params, "headers": headers})
        return self.response


def test_news_provider_uses_auth_header_and_returns_articles(monkeypatch):
    articles = [{"title": "Gold market update", "url": "https://example.com/story"}]
    calls = []
    monkeypatch.setattr(
        "app.news.providers.httpx.AsyncClient",
        lambda **kwargs: FakeAsyncClient(FakeResponse({"status": "ok", "articles": articles}), calls),
    )

    result = asyncio.run(NewsProvider("test-news-key").retrieve())

    assert result == articles
    assert len(calls) == 1
    assert calls[0]["url"] == "https://newsapi.org/v2/everything"
    assert calls[0]["headers"] == {"X-Api-Key": "test-news-key"}
    assert calls[0]["params"]["language"] == "en"
    assert calls[0]["params"]["sortBy"] == "publishedAt"
    assert calls[0]["params"]["pageSize"] == 30
    assert calls[0]["params"]["q"]


def test_twelve_data_quote_maps_provider_shape_to_market_tick(monkeypatch):
    calls = []
    current_quote_timestamp = int((datetime.now(timezone.utc) - timedelta(seconds=5)).timestamp())
    monkeypatch.setattr(
        "app.market.twelvedata_provider.httpx.AsyncClient",
        lambda **kwargs: FakeAsyncClient(
            FakeResponse({
                "close": "2345.60",
                "bid": "2345.50",
                "ask": "2345.70",
                "timestamp": "1764752400",
                "last_quote_at": current_quote_timestamp,
            }),
            calls,
        ),
    )

    tick = asyncio.run(TwelveDataProvider("test-market-key").get_quote("XAU/USD"))

    assert tick.symbol == "XAU/USD"
    assert tick.bid == 2345.5
    assert tick.ask == 2345.7
    assert tick.mid == 2345.6
    assert tick.spread == pytest.approx(0.2)
    assert tick.provider == "twelvedata"
    assert tick.timestamp == datetime.fromtimestamp(current_quote_timestamp, timezone.utc)
    assert tick.retrieved_at.tzinfo == timezone.utc
    assert tick.delayed is False
    assert calls[0]["url"] == "https://api.twelvedata.com/quote"
    assert calls[0]["params"] == {"symbol": "XAU/USD", "apikey": "test-market-key"}


def test_twelve_data_rejects_future_quote_timestamp(monkeypatch):
    future_timestamp = int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp())
    monkeypatch.setattr(
        "app.market.twelvedata_provider.httpx.AsyncClient",
        lambda **kwargs: FakeAsyncClient(
            FakeResponse({"close": "2345.60", "last_quote_at": future_timestamp}),
            [],
        ),
    )

    with pytest.raises(RuntimeError, match="future"):
        asyncio.run(TwelveDataProvider("test-market-key").get_quote("XAU/USD"))


def test_twelve_data_candles_are_ordered_and_normalized(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "app.market.twelvedata_provider.httpx.AsyncClient",
        lambda **kwargs: FakeAsyncClient(
            FakeResponse({
                "values": [
                    {"datetime": "2026-12-03 11:00:00", "open": "11", "high": "13",
                     "low": "10", "close": "12", "volume": ""},
                    {"datetime": "2026-12-03 10:00:00", "open": "9", "high": "12",
                     "low": "8", "close": "11", "volume": "42"},
                ]
            }),
            calls,
        ),
    )

    candles = asyncio.run(TwelveDataProvider("test-market-key").get_candles("XAU/USD", "1h", 2))

    assert [candle.close for candle in candles] == [11.0, 12.0]
    assert candles[0].timestamp == datetime(2026, 12, 3, 10, tzinfo=timezone.utc)
    assert candles[0].volume == 42.0
    assert candles[1].volume is None
    assert calls[0]["url"] == "https://api.twelvedata.com/time_series"
    assert calls[0]["params"]["symbol"] == "XAU/USD"
    assert calls[0]["params"]["interval"] == "1h"
    assert calls[0]["params"]["outputsize"] == 2
    assert calls[0]["params"]["timezone"] == "UTC"


@pytest.mark.parametrize(
    ("timestamp_age", "retrieval_age", "delayed", "expected"),
    [
        (10, 1, False, "LIVE"),
        (400, 1, False, "STALE"),
        (10, 400, False, "CACHED"),
        (10, 1, True, "DELAYED"),
        (-10, 1, False, "FUTURE TIMESTAMP"),
    ],
)
def test_price_service_distinguishes_market_data_states(
    monkeypatch, timestamp_age, retrieval_age, delayed, expected
):
    now = datetime.now(timezone.utc)
    tick = MarketTick(
        "XAU/USD",
        2345,
        2346,
        2345.5,
        1,
        now - timedelta(seconds=timestamp_age),
        "test",
        retrieved_at=now - timedelta(seconds=retrieval_age),
        delayed=delayed,
    )
    service = PriceService.__new__(PriceService)
    service.last_tick = tick
    monkeypatch.setattr(
        "app.market.price_service.get_settings",
        lambda: SimpleNamespace(market_freshness_seconds=300),
    )

    state, _, _ = service.market_state()

    assert state == expected
    assert service.freshness()[0] is (expected == "LIVE")
