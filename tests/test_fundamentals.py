import os

import pandas as pd

from data import fundamentals
from data.fundamentals import _pick_row, _year_end_price, finansallari_getir
from data.fundamentals_demo import demo_fundamentals


def test_pick_row_flexible_matching():
    df = pd.DataFrame({pd.Timestamp("2024-12-31"): [100]}, index=["NetIncome"])
    row = _pick_row(df, ["Net Income", "NetIncome"])
    assert row is not None
    assert float(row.iloc[0]) == 100


def test_year_end_price_previous_trading_day():
    idx = pd.to_datetime(["2024-12-27", "2024-12-30", "2025-01-02"])
    close = pd.Series([10.0, 11.0, 12.0], index=idx)
    val = _year_end_price(close, pd.Timestamp("2024-12-31"))
    assert val == 11.0


def test_demo_determinism():
    df1 = demo_fundamentals("THYAO", years=5)
    df2 = demo_fundamentals("THYAO", years=5)
    assert df1.equals(df2)
    assert len(df1) == 5


def test_finansallari_getir_demo_mode(monkeypatch):
    monkeypatch.setenv("BIST_DEMO", "1")
    fundamentals._CACHE.clear()
    df, source, warning = finansallari_getir("ASELS")
    assert source == "demo"
    assert df is not None and len(df) == 5
    assert df.attrs.get("demo") is True
    assert "demo" in warning.lower()


def test_missing_data_to_none(monkeypatch):
    monkeypatch.setenv("BIST_DEMO", "1")
    fundamentals._CACHE.clear()
    df, _, _ = finansallari_getir("THYAO")
    # Demo veri içinde hesaplanan kolonlar bulunmalı
    assert "EPS" in df.columns and "F/K" in df.columns


def test_live_build_warn_for_less_than_five_years(monkeypatch):
    monkeypatch.delenv("BIST_DEMO", raising=False)

    class FakeTicker:
        def __init__(self):
            cols = [pd.Timestamp("2023-12-31"), pd.Timestamp("2024-12-31")]
            self.financials = pd.DataFrame(
                {
                    cols[0]: [1000.0, 10000.0, 2000.0],
                    cols[1]: [1200.0, 11000.0, 2300.0],
                },
                index=["Net Income", "Total Revenue", "EBITDA"],
            )
            self.balance_sheet = pd.DataFrame(
                {
                    cols[0]: [5000.0, 3000.0],
                    cols[1]: [5600.0, 3100.0],
                },
                index=["Stockholders Equity", "Total Assets"],
            )
            self.cashflow = pd.DataFrame({cols[0]: [200.0], cols[1]: [250.0]}, index=["Free Cash Flow"])
            self.info = {"ordinarySharesNumber": 100.0}

        def history(self, period="10y", auto_adjust=False):
            idx = pd.to_datetime(["2023-12-29", "2024-12-30"])
            return pd.DataFrame({"Close": [10.0, 12.0]}, index=idx)

    class FakeYF:
        @staticmethod
        def Ticker(_):
            return FakeTicker()

    monkeypatch.setitem(__import__("sys").modules, "yfinance", FakeYF)
    fundamentals._CACHE.clear()
    df, source, warning = fundamentals.finansallari_getir("FAKE")
    assert source == "yfinance"
    assert df is not None and len(df) == 2
    assert warning is not None and "5. yıl" in warning


def test_network_error_returns_accessible_message(monkeypatch):
    monkeypatch.delenv("BIST_DEMO", raising=False)

    class BoomYF:
        @staticmethod
        def Ticker(_):
            raise RuntimeError("network down")

    monkeypatch.setitem(__import__("sys").modules, "yfinance", BoomYF)
    fundamentals._CACHE.clear()
    df, source, warning = fundamentals.finansallari_getir("ERR")
    assert df is None
    assert source == "erişilemiyor"
    assert warning is not None


def test_cache_returns_same_object_in_ttl(monkeypatch):
    monkeypatch.setenv("BIST_DEMO", "1")
    fundamentals._CACHE.clear()
    df1, _, _ = fundamentals.finansallari_getir("KRDMD")
    df2, _, _ = fundamentals.finansallari_getir("KRDMD")
    assert id(df1) == id(df2)
