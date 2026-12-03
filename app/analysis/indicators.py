import numpy as np
import pandas as pd


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gains = gains.rolling(period).mean()
    avg_losses = losses.rolling(period).mean()
    rs = avg_gains / avg_losses.replace(0, np.nan)
    result = 100 - (100 / (1 + rs))
    result = result.mask(avg_losses.eq(0) & avg_gains.gt(0), 100.0)
    result = result.mask(avg_losses.gt(0) & avg_gains.eq(0), 0.0)
    return result.fillna(50.0)


def atr(data: pd.DataFrame, period: int = 14) -> pd.Series:
    high_low = data["high"] - data["low"]
    high_close = (data["high"] - data["close"].shift()).abs()
    low_close = (data["low"] - data["close"].shift()).abs()
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return true_range.rolling(period).mean()


def bollinger_bands(series: pd.Series, period: int = 20):
    middle = series.rolling(period).mean()
    std = series.rolling(period).std()
    return middle, middle + 2 * std, middle - 2 * std
