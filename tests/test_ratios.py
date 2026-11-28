import pandas as pd

from analysis.ratios import (
    borc_ozkaynak,
    cari_oran,
    favok_marj,
    fk,
    net_marj,
    ozet_tablo,
    pddd,
    roa,
    roe,
    saglik_skoru,
    trend_yonu,
    yillik_buyume,
)


def test_basic_ratio_functions():
    assert roe(10, 100) == 0.1
    assert roa(10, 200) == 0.05
    assert net_marj(20, 100) == 0.2
    assert favok_marj(30, 100) == 0.3
    assert borc_ozkaynak(40, 80) == 0.5
    assert cari_oran(120, 60) == 2.0


def test_invalid_divisions():
    assert roe(10, 0) is None
    assert roa(None, 20) is None
    assert cari_oran(10, 0) is None


def test_fk_pddd_negative_edge_cases():
    assert fk(100, -2) is None
    assert fk(100, 0) is None
    assert pddd(50, -1) is None
    assert pddd(50, 0) is None


def test_fk_pddd_positive():
    assert fk(100, 5) == 20
    assert pddd(50, 10) == 5


def test_yillik_buyume_cagr_and_changes():
    s = pd.Series([100, 121, 133.1], index=["2022", "2023", "2024"])
    out = yillik_buyume(s)
    assert out["cagr"] is not None
    assert abs(out["cagr"] - 0.1537) < 0.01
    assert "2023" in out["yillik_degisim"] and "2024" in out["yillik_degisim"]


def test_yillik_buyume_insufficient_data():
    out = yillik_buyume(pd.Series([100]))
    assert out["cagr"] is None
    assert out["yillik_degisim"] == {}


def test_trend_yonu_cases():
    assert trend_yonu(pd.Series([1, 2, 3, 4])) == "artıyor"
    assert trend_yonu(pd.Series([4, 3, 2, 1])) == "azalıyor"
    assert trend_yonu(pd.Series([100, 101, 100.5, 101])) == "yatay"


def test_ozet_tablo_columns():
    df = pd.DataFrame(
        {
            "Yıl": ["2023", "2024"],
            "Gelir": [100, 110],
            "Net Kâr": [10, 12],
            "FAVÖK": [15, 16],
            "Özkaynak": [50, 55],
            "Toplam Varlık": [130, 140],
            "EPS": [1.0, 1.2],
            "BVPS": [5.0, 5.5],
            "ROE": [0.2, 0.22],
            "ROA": [0.08, 0.09],
            "Net Marj": [0.1, 0.11],
            "FAVÖK Marj": [0.15, 0.145],
            "Borç/Özkaynak": [0.9, 0.8],
            "Cari Oran": [1.4, 1.5],
            "F/K": [10, 11],
            "PD/DD": [2.0, 2.1],
        }
    )
    out = ozet_tablo(df)
    assert out.index.name == "Yıl"
    assert "F/K" in out.columns and "PD/DD" in out.columns


def test_saglik_skoru_range_and_text():
    df = pd.DataFrame(
        {
            "Yıl": ["2022", "2023", "2024"],
            "Gelir": [100, 110, 125],
            "ROE": [0.1, 0.12, 0.14],
            "Net Marj": [0.08, 0.09, 0.1],
            "Borç/Özkaynak": [1.4, 1.2, 1.0],
            "FAVÖK Marj": [0.12, 0.13, 0.14],
        }
    )
    score, comps, txt = saglik_skoru(df)
    assert 0 <= score <= 100
    assert set(comps.keys()) == {"ROE", "Net Marj", "Borç/Özkaynak", "FAVÖK Marj", "Gelir Büyümesi"}
    assert "yatırım tavsiyesi değildir" in txt.lower()


def test_saglik_skoru_negative_equity_eps_context():
    df = pd.DataFrame(
        {
            "Yıl": ["2023", "2024"],
            "Gelir": [120, 100],
            "ROE": [-0.2, -0.3],
            "Net Marj": [-0.1, -0.08],
            "Borç/Özkaynak": [3.2, 3.5],
            "FAVÖK Marj": [0.01, -0.02],
        }
    )
    score, _, _ = saglik_skoru(df)
    assert 0 <= score <= 100
