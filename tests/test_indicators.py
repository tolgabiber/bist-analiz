import numpy as np
import pandas as pd

from analysis.indicators import annualized_volatility, atr, max_drawdown, risk_metrics, rsi, sharpe_ratio


def sample_df(n=260):
    idx = pd.bdate_range("2024-01-01", periods=n)
    close = pd.Series(np.linspace(100, 150, n) + np.sin(np.arange(n) / 8), index=idx)
    open_ = close * 0.995
    high = close * 1.01
    low = close * 0.99
    vol = pd.Series(1_000_000 + np.arange(n) * 1000, index=idx)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol})


def test_rsi_bounds():
    rs = rsi(sample_df()["Close"])
    v = rs.dropna().iloc[-1]
    assert 0 <= v <= 100


def test_atr_positive():
    a = atr(sample_df(), 14)
    assert a.dropna().iloc[-1] > 0


def test_volatility_non_negative():
    v = annualized_volatility(sample_df()["Close"])
    assert v >= 0


def test_max_drawdown_non_positive():
    dd = max_drawdown(sample_df()["Close"])
    assert dd <= 0


def test_sharpe_number():
    s = sharpe_ratio(sample_df()["Close"])
    assert s == s


def test_risk_metrics_keys():
    metrics = risk_metrics(sample_df())
    assert {"volatilite", "max_drawdown", "sharpe", "atr14", "beta"}.issubset(metrics.keys())
