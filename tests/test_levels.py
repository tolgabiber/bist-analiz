import numpy as np
import pandas as pd

from analysis.levels import fibonacci_retracement_levels, pivot_points_classic, support_resistance_levels


def sample_df(n=320):
    idx = pd.bdate_range("2023-01-01", periods=n)
    base = np.linspace(50, 120, n) + np.sin(np.arange(n) / 5) * 3
    close = pd.Series(base, index=idx)
    open_ = close * 0.998
    high = close * 1.015
    low = close * 0.985
    vol = pd.Series(1_200_000 + np.arange(n) * 500, index=idx)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol})


def test_support_resistance_counts():
    df = sample_df()
    s, r = support_resistance_levels(df, float(df["Close"].iloc[-1]))
    assert len(s) == 4 and len(r) == 6


def test_pivot_has_all_levels():
    piv = pivot_points_classic(sample_df())
    assert set(piv.keys()) == {"P", "R1", "S1", "R2", "S2", "R3", "S3"}


def test_fibonacci_has_levels():
    fib = fibonacci_retracement_levels(sample_df())
    assert set(fib.keys()) == {"%23,6", "%38,2", "%50,0", "%61,8"}
