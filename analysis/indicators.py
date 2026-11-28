import numpy as np
import pandas as pd


def moving_average(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window).mean()


def rsi(series: pd.Series, n: int = 14) -> pd.Series:
    diff = series.diff()
    gain = diff.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-diff.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    loss_safe = loss.replace(0, 1e-12)
    rs = gain / loss_safe
    return (100 - 100 / (1 + rs)).clip(0, 100)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift()).abs()
    low_close = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def annualized_volatility(close: pd.Series) -> float:
    ret = close.pct_change().dropna()
    if ret.empty:
        return np.nan
    return float(ret.std() * np.sqrt(252) * 100)


def max_drawdown(close: pd.Series) -> float:
    if close.empty:
        return np.nan
    roll_max = close.cummax()
    dd = close / roll_max - 1
    return float(dd.min() * 100)


def sharpe_ratio(close: pd.Series, risk_free_rate: float = 0.0) -> float:
    ret = close.pct_change().dropna()
    if len(ret) < 2 or ret.std() == 0:
        return np.nan
    daily_rf = risk_free_rate / 252
    excess = ret - daily_rf
    return float((excess.mean() / excess.std()) * np.sqrt(252))


def beta_against(asset_close: pd.Series, benchmark_close: pd.Series) -> float:
    if benchmark_close is None or len(benchmark_close) < 60:
        return np.nan
    ac = asset_close.copy()
    bc = benchmark_close.copy()
    ac.index = ac.index.tz_localize(None) if getattr(ac.index, "tz", None) is not None else ac.index
    bc.index = bc.index.tz_localize(None) if getattr(bc.index, "tz", None) is not None else bc.index
    merged = pd.concat([ac.pct_change(), bc.pct_change()], axis=1, join="inner").dropna().tail(252)
    if len(merged) < 60 or merged.iloc[:, 1].var() == 0:
        return np.nan
    return float(merged.iloc[:, 0].cov(merged.iloc[:, 1]) / merged.iloc[:, 1].var())


def risk_metrics(df: pd.DataFrame, benchmark_close: pd.Series | None = None) -> dict:
    close = df["Close"]
    atr14 = atr(df, 14)
    return {
        "volatilite": annualized_volatility(close),
        "max_drawdown": max_drawdown(close),
        "sharpe": sharpe_ratio(close),
        "atr14": float(atr14.iloc[-1]) if len(atr14) else np.nan,
        "beta": beta_against(close, benchmark_close),
    }
