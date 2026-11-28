import numpy as np
import pandas as pd


def support_resistance_levels(df: pd.DataFrame, current_price: float, lookback: int = 500) -> tuple[list[float], list[float]]:
    """Yerel ekstremum + kümeleme ile destek/direnç üretir."""
    recent = df.tail(lookback)
    w = 5
    highs, lows = recent["High"].values, recent["Low"].values
    points: list[float] = []

    for i in range(w, len(recent) - w):
        if highs[i] == highs[i - w:i + w + 1].max():
            points.append(float(highs[i]))
        if lows[i] == lows[i - w:i + w + 1].min():
            points.append(float(lows[i]))

    points += [float(recent["High"].tail(252).max()), float(recent["Low"].tail(252).min())]
    points.sort()

    clusters: list[list[float]] = []
    for p in points:
        if clusters and abs(p - np.mean(clusters[-1])) / p < 0.015:
            clusters[-1].append(p)
        else:
            clusters.append([p])

    levels = [float(np.mean(c)) for c in clusters]

    def thin(items: list[float]) -> list[float]:
        out = []
        for p in items:
            if all(abs(p - q) / q > 0.02 for q in out):
                out.append(p)
        return out

    supports = thin(sorted([p for p in levels if p < current_price * 0.995], reverse=True))[:4]
    resistances = thin(sorted([p for p in levels if p > current_price * 1.005]))[:6]

    while len(supports) < 4:
        supports.append((supports[-1] if supports else current_price) * 0.95)
    while len(resistances) < 6:
        resistances.append((resistances[-1] if resistances else current_price) * 1.05)

    return supports, resistances


def pivot_points_classic(df: pd.DataFrame) -> dict:
    last = df.iloc[-1]
    h, l, c = float(last["High"]), float(last["Low"]), float(last["Close"])
    p = (h + l + c) / 3
    return {
        "P": p,
        "R1": 2 * p - l,
        "S1": 2 * p - h,
        "R2": p + (h - l),
        "S2": p - (h - l),
        "R3": h + 2 * (p - l),
        "S3": l - 2 * (h - p),
    }


def fibonacci_retracement_levels(df: pd.DataFrame, period: int = 252) -> dict:
    data = df.tail(period)
    high = float(data["High"].max())
    low = float(data["Low"].min())
    diff = high - low
    return {
        "%23,6": high - diff * 0.236,
        "%38,2": high - diff * 0.382,
        "%50,0": high - diff * 0.5,
        "%61,8": high - diff * 0.618,
    }
