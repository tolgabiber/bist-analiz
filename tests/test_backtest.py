import numpy as np
import pandas as pd

from analysis.backtest import ma_cross_backtest


def sample_df(n=500):
    idx = pd.bdate_range("2022-01-01", periods=n)
    noise = np.random.default_rng(42).normal(0, 1, n).cumsum()
    close = pd.Series(100 + noise + np.linspace(0, 30, n), index=idx)
    return pd.DataFrame({"Close": close})


def test_backtest_outputs():
    out = ma_cross_backtest(sample_df(), fast=30, slow=120)
    assert "data" in out
    assert isinstance(out["trade_count"], int)
    assert out["max_drawdown"] <= 0
