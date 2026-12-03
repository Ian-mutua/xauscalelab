from datetime import datetime, timezone
from app.analysis.engine import AnalysisResult
from app.market.data_provider import MarketTick
from app.signals.generator import generate_signal
from app.signals.lifecycle import next_signal_state


def test_generate_no_trade_for_neutral_analysis():
    tick = MarketTick("XAUUSD", 2299, 2301, 2300, 2, datetime.now(timezone.utc), "test")
    analysis = AnalysisResult("Neutral", "Consolidating", 2290, 2310, 10, 50, 2300, 2300, 2300, 2300, [], ["Mixed"])
    assert generate_signal(tick, analysis) is None


def test_lifecycle_tracks_tp_before_terminal_state():
    tick = MarketTick("XAUUSD", 2314, 2316, 2315, 2, datetime.now(timezone.utc), "test")
    state, price = next_signal_state("PUBLISHED", "BUY", 2298, 2302, 2310, 2320, 2330, 2290, tick)
    assert state == "TP1 HIT"
    assert price == 2315


def test_signal_lifecycle_continues_tracking_after_first_target():
    tick = MarketTick("XAUUSD", 2324, 2326, 2325, 2, datetime.now(timezone.utc), "test")
    state, price = next_signal_state("TP1 HIT", "BUY", 2298, 2302, 2310, 2320, 2330, 2290, tick)
    assert state == "TP2 HIT"
    assert price == 2325
