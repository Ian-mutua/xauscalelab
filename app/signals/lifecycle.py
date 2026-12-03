from app.market.data_provider import MarketTick


def next_signal_state(status: str, direction: str, entry_low: float, entry_high: float,
                     tp1: float, tp2: float, tp3: float, stop_loss: float,
                     tick: MarketTick) -> tuple[str, float | None]:
    price = tick.mid
    if status in ("STOP LOSS HIT", "TP3 HIT", "INVALIDATED", "CANCELLED", "EXPIRED"):
        return status, None

    if direction == "BUY":
        if price <= stop_loss:
            return "STOP LOSS HIT", price
        if price >= tp3:
            return "TP3 HIT", price
        if price >= tp2:
            return "TP2 HIT", price
        if price >= tp1:
            return "TP1 HIT", price
        if entry_low <= price <= entry_high:
            return "ENTRY REACHED", price
    else:
        if price >= stop_loss:
            return "STOP LOSS HIT", price
        if price <= tp3:
            return "TP3 HIT", price
        if price <= tp2:
            return "TP2 HIT", price
        if price <= tp1:
            return "TP1 HIT", price
        if entry_low <= price <= entry_high:
            return "ENTRY REACHED", price
    return "ACTIVE PRICE TRACKING", price
