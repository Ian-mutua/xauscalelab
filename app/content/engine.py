from datetime import datetime
from app.utils.time import format_eat


EDUCATION = [
    ("Understanding XAUUSD", "XAUUSD represents the U.S. dollar price of one troy ounce of gold. XAU is gold and USD is the U.S. dollar."),
    ("Market structure", "A bullish structure develops through higher highs and higher lows; bearish structure develops through lower lows and lower highs."),
    ("Liquidity", "Liquidity refers to clusters of resting interest around obvious highs, lows and consolidation boundaries."),
    ("Risk management", "Risk should be defined before entry, with position size based on the distance to invalidation rather than expected profit."),
    ("ATR", "Average True Range measures recent price movement and helps evaluate volatility and sensible stop distance."),
    ("Break of Structure", "A Break of Structure occurs when price decisively moves beyond a meaningful prior swing. A wick alone may not establish acceptance."),
    ("Change of Character", "A Change of Character is an early potential shift in market behavior; wait for follow-through rather than treating it as certainty."),
    ("Fair Value Gaps", "A Fair Value Gap is a three-candle price imbalance. It marks an area to observe, not a guarantee that price will revisit it."),
    ("Support and Resistance", "Support and resistance are zones inferred from repeated reactions. Treat them as areas, not exact barriers."),
    ("Moving averages", "Moving averages smooth price history. They can help describe trend but lag and should not be used alone."),
    ("RSI", "RSI measures recent momentum. Overbought or oversold readings can persist during strong trends and are not automatic reversal signals."),
    ("Economic news", "Around high-impact releases, spreads and volatility can change quickly. Waiting for verified data and price confirmation can reduce uncertainty."),
    ("Candlestick context", "A candle pattern matters more when it forms at a meaningful level and agrees with broader context."),
    ("Trading psychology", "A written plan can help separate a valid setup from the urge to recover a loss or chase a move."),
    ("Order Blocks", "Order Block is a chart-analysis term for a price area preceding an impulsive move; its interpretation is subjective and needs confirmation."),
    ("Gold and yields", "Gold does not pay interest, so changes in real yields can influence its relative appeal. The relationship is not constant."),
    ("Trading sessions", "Liquidity and volatility vary by session and day. Observe the actual market rather than assuming a session will behave a certain way."),
    ("Position sizing", "Position size depends on the planned risk and the distance to invalidation. A wider stop generally requires smaller exposure for the same risk."),
    ("Breakout confirmation", "A breakout is more credible when price holds beyond a level and market structure supports the move; false breaks remain possible."),
    ("Trading journal", "Recording the setup thesis, invalidation and outcome helps review decision quality without confusing a good process with one result."),
]

QUESTIONS = [
    "Which trading session do you prefer for monitoring XAUUSD: London or New York?",
    "Do you prefer continuation setups or liquidity-reversal setups?",
    "What market concept would you like explained next?",
    "When gold is volatile, do you reduce size or wait for confirmation?",
    "Which matters most in your plan: structure, risk limits, or patience?",
    "How do you confirm that a breakout has acceptance rather than a brief wick?",
    "What is one risk-management rule you always try to follow?",
    "Which topic should our next education post cover: FVGs, RSI, or session behavior?",
]

QUOTES = [
    "A disciplined decision can be valuable even when the outcome is uncertain.",
    "Patience is part of risk management: not every price move is an opportunity.",
    "Consistency comes from following a process, not from predicting every candle.",
    "Protecting capital keeps future decisions possible.",
    "A missed setup is usually less costly than an unplanned one.",
    "Good analysis includes the conditions that would prove it wrong.",
]

JOKES = [
    "Gold moved two dollars while I blinked. The chart apparently had somewhere to be.",
    "My favorite indicator is patience. It rarely repaints, but I still ignore it sometimes.",
    "Gold said, “watch this level.” Then it watched me watch it.",
    "A trader's coffee gets cold waiting for confirmation. At least the plan stayed warm.",
]

FACTS = [
    ("Gold measurement", "A troy ounce, commonly used for precious metals, is approximately 31.1035 grams."),
    ("Gold symbol", "The chemical symbol for gold is Au, from the Latin word aurum."),
    ("Gold quote", "In XAUUSD, the quoted price conventionally expresses U.S. dollars per troy ounce of gold."),
    ("Market note", "Spot gold and exchange-traded gold futures are related markets, but their prices and contract terms are not identical."),
]

def education(index: int) -> tuple[str, str]:
    return EDUCATION[index % len(EDUCATION)]


def question(index: int) -> str:
    return "💬 " + QUESTIONS[index % len(QUESTIONS)]


def greeting(now: datetime, variant: int = 0) -> str:
    hour = now.hour
    part = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    endings = [
        "We’re tracking verified XAUUSD structure and relevant market developments.",
        "Take a measured approach; the market will provide more information as the session unfolds.",
        "Stay curious, keep risk defined, and let confirmed data guide the discussion.",
        "We’ll share market context when the data supports a useful update.",
    ]
    return f"🟡 {part}. {endings[variant % len(endings)]}"


def quote(index: int) -> str:
    return "🧠 <b>Trading reflection</b>\n\n" + QUOTES[index % len(QUOTES)] + "\n\n— XAU_ScaleLab"


def joke(index: int) -> str:
    return "🙂 <b>A little market humor</b>\n\n" + JOKES[index % len(JOKES)]


def fact(index: int) -> tuple[str, str]:
    return FACTS[index % len(FACTS)]


def market_update(price: float, timestamp: datetime, bias: str, condition: str) -> str:
    return (
        "📊 <b>XAU_ScaleLab | XAUUSD Update</b>\n\n"
        f"Price: <b>{price:.2f}</b>\n"
        f"Bias: {bias}\n"
        f"Condition: {condition}\n"
        f"Updated: {format_eat(timestamp)}\n\n"
        "No trade is implied. Verify current price before analytical decisions."
    )
