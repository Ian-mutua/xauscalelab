from datetime import datetime, timedelta, timezone
from app.analysis.engine import analyse
from app.market.data_provider import Candle


def test_analyse_returns_structured_result():
    now = datetime.now(timezone.utc)
    candles = []
    price = 2300.0
    for index in range(220):
        candles.append(Candle(now + timedelta(minutes=index), price - 0.2, price + 2.0, price - 2.0, price))
        price += 0.1
    result = analyse(candles)
    assert result.support <= result.resistance
    assert result.market_condition in {"High-volatility", "Low-volatility", "Consolidating"}
    assert 0 <= result.rsi <= 100


def test_analyse_rejects_insufficient_history():
    now = datetime.now(timezone.utc)
    candles = [Candle(now, 2300, 2301, 2299, 2300)]
    try:
        analyse(candles)
        assert False, "Expected insufficient history error"
    except RuntimeError:
        pass
