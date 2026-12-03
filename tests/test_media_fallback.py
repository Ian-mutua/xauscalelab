import asyncio
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image

from app.media.chart_generator import xauusd_context_chart


def test_chart_is_rendered_from_verified_ohlc():
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    candles = [
        SimpleNamespace(
            timestamp=now - timedelta(hours=47 - index),
            open=2300 + index,
            high=2302 + index,
            low=2298 + index,
            close=2301 + index,
        )
        for index in range(48)
    ]

    class FakePriceService:
        async def candles(self, interval, outputsize):
            assert interval == "1h"
            assert outputsize == 48
            return candles

    image_bytes = asyncio.run(xauusd_context_chart(FakePriceService()))
    with Image.open(BytesIO(image_bytes)) as image:
        assert image.format == "PNG"
        assert image.width >= 1000
        assert image.height >= 500


def test_chart_rejects_future_candles():
    now = datetime.now(timezone.utc)
    candles = [
        SimpleNamespace(
            timestamp=now + timedelta(hours=index + 1),
            open=2300,
            high=2302,
            low=2298,
            close=2301,
        )
        for index in range(12)
    ]

    class FakePriceService:
        async def candles(self, interval, outputsize):
            return candles

    with pytest.raises(RuntimeError, match="future"):
        asyncio.run(xauusd_context_chart(FakePriceService()))
