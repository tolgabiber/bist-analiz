import numpy as np
import pandas as pd


def _valid(x):
    return x is not None and x == x


def _safe_div(num, den):
    if not _valid(num) or not _valid(den) or den == 0:
        return None
    return float(num / den)


def roe(net_income, equity):
    return _safe_div(net_income, equity)


def roa(net_income, total_assets):
    return _safe_div(net_income, total_assets)


def net_marj(net_income, revenue):
    return _safe_div(net_income, revenue)


def favok_marj(ebitda, revenue):
    return _safe_div(ebitda, revenue)


def borc_ozkaynak(total_debt, equity):
    return _safe_div(total_debt, equity)


def fk(price, eps):
    if not _valid(price) or not _valid(eps) or eps <= 0:
        return None
    return float(price / eps)


def pddd(price, bvps):
    if not _valid(price) or not _valid(bvps) or bvps <= 0:
        return None
    return float(price / bvps)


def cari_oran(current_assets, current_liabilities):
    return _safe_div(current_assets, current_liabilities)


def yillik_buyume(seri) -> dict:
    s = pd.Series(seri).dropna()
    if len(s) < 2:
        return {"cagr": None, "yillik_degisim": {}}

    first = float(s.iloc[0])
    last = float(s.iloc[-1])
    years = len(s) - 1

    cagr = None
    if first > 0 and years > 0:
        cagr = float((last / first) ** (1 / years) - 1)

    pct = s.pct_change() * 100
    pct = pct.replace([np.inf, -np.inf], np.nan).dropna()
    y_map = {}
    for idx, val in pct.items():
        y_map[str(idx)] = float(val)

    return {"cagr": cagr, "yillik_degisim": y_map}


def trend_yonu(seri) -> str:
    s = pd.Series(seri).dropna()
    if len(s) < 3:
        return "yatay"
    last3 = s.iloc[-3:].astype(float)
    x = np.arange(len(last3))
    slope = np.polyfit(x, last3.values, 1)[0]

    base = abs(last3.iloc[0]) if last3.iloc[0] != 0 else 1.0
    rel = slope / base
    if rel > 0.03:
        return "artıyor"
    if rel < -0.03:
        return "azalıyor"
    return "yatay"


def ozet_tablo(df: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "Yıl",
        "Gelir",
        "Net Kâr",
        "FAVÖK",
        "Özkaynak",
        "Toplam Varlık",
        "EPS",
        "BVPS",
        "ROE",
        "ROA",
        "Net Marj",
        "FAVÖK Marj",
        "Borç/Özkaynak",
        "Cari Oran",
        "F/K",
        "PD/DD",
    ]
    available = [c for c in cols if c in df.columns]
    out = df[available].copy()
    if "Yıl" in out.columns:
        out = out.set_index("Yıl")
    return out


def _score_clip(x):
    return max(0.0, min(100.0, float(x)))


def saglik_skoru(df: pd.DataFrame):
    """Bilanço kalitesi için deterministik bir gösterge skoru döndürür (yatırım tavsiyesi değildir)."""
    if df is None or df.empty:
        return 0, {}, "Veri yok; skor hesaplanamadı."

    row = df.iloc[-1]

    roe_v = row.get("ROE")
    net_v = row.get("Net Marj")
    debt_v = row.get("Borç/Özkaynak")
    favok_v = row.get("FAVÖK Marj")
    growth = yillik_buyume(df.get("Gelir", pd.Series(dtype=float))).get("cagr")

    b_roe = 0 if roe_v is None or roe_v != roe_v else _score_clip((roe_v + 0.05) / 0.30 * 100)
    b_net = 0 if net_v is None or net_v != net_v else _score_clip((net_v + 0.02) / 0.22 * 100)
    b_debt = 0 if debt_v is None or debt_v != debt_v else _score_clip((2.5 - debt_v) / 2.5 * 100)
    b_favok = 0 if favok_v is None or favok_v != favok_v else _score_clip((favok_v + 0.02) / 0.28 * 100)
    b_grow = 0 if growth is None or growth != growth else _score_clip((growth + 0.02) / 0.20 * 100)

    weights = {
        "ROE": 0.25,
        "Net Marj": 0.20,
        "Borç/Özkaynak": 0.20,
        "FAVÖK Marj": 0.20,
        "Gelir Büyümesi": 0.15,
    }
    comps = {
        "ROE": b_roe,
        "Net Marj": b_net,
        "Borç/Özkaynak": b_debt,
        "FAVÖK Marj": b_favok,
        "Gelir Büyümesi": b_grow,
    }

    score = sum(comps[k] * weights[k] for k in weights)
    score = int(round(_score_clip(score), 0))

    desc = (
        "Skor, ROE/net marj/borçluluk/FAVÖK marjı/büyüme bileşenlerinden türetilen "
        "0-100 arası bilanço kalitesi göstergesidir; yatırım tavsiyesi değildir."
    )
    return score, comps, desc
