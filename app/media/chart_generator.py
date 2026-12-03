from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
import math

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


async def xauusd_context_chart(price_service) -> bytes:
    candles = await price_service.candles("1h", 48)
    if len(candles) < 12:
        raise RuntimeError("Not enough verified XAUUSD candles to render a context chart")

    if any(
        candle.timestamp.tzinfo is None or candle.timestamp.utcoffset() is None
        for candle in candles
    ):
        raise RuntimeError("Candle data contains a timestamp without timezone information")
    times = [candle.timestamp.astimezone(timezone.utc) for candle in candles]
    now = datetime.now(timezone.utc)
    if any(left >= right for left, right in zip(times, times[1:])):
        raise RuntimeError("Candle timestamps are not in ascending order")
    if times[-1] > now:
        raise RuntimeError("Latest candle is timestamped in the future")
    if now - times[-1] > timedelta(hours=2):
        raise RuntimeError("Latest hourly candle is too old for a context chart")

    ohlc = [
        (candle.open, candle.high, candle.low, candle.close)
        for candle in candles
    ]
    if any(
        not all(math.isfinite(value) and value > 0 for value in values)
        or values[1] < max(values[0], values[3])
        or values[2] > min(values[0], values[3])
        or values[1] < values[2]
        for values in ohlc
    ):
        raise RuntimeError("Candle data contains invalid OHLC values")

    figure, axis = plt.subplots(figsize=(10, 5), facecolor="#111111")
    axis.set_facecolor("#111111")
    candle_width = 0.025
    for timestamp, (open_price, high, low, close) in zip(times, ohlc):
        color = "#36B37E" if close >= open_price else "#E5534B"
        axis.vlines(timestamp, low, high, color=color, linewidth=1)
        axis.add_patch(Rectangle(
            (mdates.date2num(timestamp) - candle_width / 2, min(open_price, close)),
            candle_width,
            max(abs(close - open_price), 0.01),
            facecolor=color,
            edgecolor=color,
            linewidth=0.8,
        ))
    axis.set_title("XAUUSD | Verified Market Context", color="#D4AF37", fontsize=15, loc="left")
    axis.set_ylabel("USD per troy ounce", color="#E5E5E5")
    axis.tick_params(colors="#C8C8C8")
    axis.grid(color="#444444", alpha=0.35)
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%d %b %H:%M", tz=timezone.utc))
    axis.set_xlim(times[0], times[-1] + timedelta(minutes=30))
    for spine in axis.spines.values():
        spine.set_color("#555555")
    figure.text(
        0.01,
        0.01,
        f"1h OHLC data through {times[-1].strftime('%Y-%m-%d %H:%M UTC')} — market context only.",
        color="#B5B5B5",
        fontsize=8,
    )
    figure.tight_layout(rect=(0, 0.04, 1, 1))
    output = BytesIO()
    figure.savefig(output, format="png", dpi=150, facecolor=figure.get_facecolor())
    plt.close(figure)
    return output.getvalue()
