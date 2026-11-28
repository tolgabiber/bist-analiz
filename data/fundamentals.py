import os
import time
from typing import Iterable

import numpy as np
import pandas as pd

from analysis.ratios import borc_ozkaynak, cari_oran, favok_marj, fk, net_marj, pddd, roa, roe
from data.fundamentals_demo import demo_fundamentals
from utils.formatting import normalize_symbol

CACHE_TTL = 24 * 60 * 60
_CACHE: dict[str, tuple[float, tuple[pd.DataFrame | None, str, str | None]]] = {}

FIELD_ALIASES = {
    "Net Kâr": ["Net Income", "NetIncome", "Net Income Common Stockholders", "NetIncomeCommonStockholders"],
    "Gelir": ["Total Revenue", "TotalRevenue", "Revenue"],
    "Brüt Kâr": ["Gross Profit", "GrossProfit"],
    "Faaliyet Kârı": ["Operating Income", "OperatingIncome"],
    "FAVÖK": ["EBITDA", "Ebitda"],
    "Toplam Varlık": ["Total Assets", "TotalAssets"],
    "Özkaynak": ["Stockholders Equity", "TotalStockholderEquity", "CommonStockEquity", "StockholdersEquity"],
    "Toplam Borç": ["Total Debt", "TotalDebt", "Long Term Debt", "LongTermDebt"],
    "Nakit": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments", "CashAndCashEquivalents"],
    "Serbest Nakit Akışı": ["Free Cash Flow", "FreeCashFlow"],
    "Dönen Varlıklar": ["Total Current Assets", "CurrentAssets"],
    "Kısa Vadeli Yükümlülük": ["Total Current Liabilities", "CurrentLiabilities"],
}

SHARE_KEYS = [
    "ordinarySharesNumber",
    "shareIssued",
    "impliedSharesOutstanding",
    "sharesOutstanding",
]


def _norm(text: str) -> str:
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def _pick_row(df: pd.DataFrame | None, aliases: Iterable[str]) -> pd.Series | None:
    if df is None or df.empty:
        return None
    alias_norm = {_norm(a) for a in aliases}
    for idx in df.index:
        if _norm(idx) in alias_norm:
            return pd.to_numeric(df.loc[idx], errors="coerce")
    return None


def _to_year_series(row: pd.Series | None) -> dict[str, float | None]:
    out = {}
    if row is None:
        return out
    for col, val in row.items():
        dt = pd.to_datetime(col, errors="coerce")
        if pd.isna(dt):
            continue
        out[str(dt.year)] = None if pd.isna(val) else float(val)
    return out


def _year_end_price(close: pd.Series, year_end: pd.Timestamp) -> float | None:
    if close is None or close.empty:
        return None
    idx = close.index
    if getattr(idx, "tz", None) is not None:
        close = close.copy()
        close.index = close.index.tz_localize(None)
    subset = close.loc[close.index <= year_end]
    if subset.empty:
        return None
    val = subset.iloc[-1]
    return None if pd.isna(val) else float(val)


def _safe_get_info(ticker) -> dict:
    try:
        return ticker.info or {}
    except Exception:
        return {}


def _compute(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["EPS"] = df.apply(lambda r: (r["Net Kâr"] / r["Dolaşımdaki Pay"]) if pd.notna(r["Net Kâr"]) and pd.notna(r["Dolaşımdaki Pay"]) and r["Dolaşımdaki Pay"] > 0 else None, axis=1)
    df["BVPS"] = df.apply(lambda r: (r["Özkaynak"] / r["Dolaşımdaki Pay"]) if pd.notna(r["Özkaynak"]) and pd.notna(r["Dolaşımdaki Pay"]) and r["Dolaşımdaki Pay"] > 0 else None, axis=1)
    df["ROE"] = df.apply(lambda r: roe(r["Net Kâr"], r["Özkaynak"]), axis=1)
    df["ROA"] = df.apply(lambda r: roa(r["Net Kâr"], r["Toplam Varlık"]), axis=1)
    df["Net Marj"] = df.apply(lambda r: net_marj(r["Net Kâr"], r["Gelir"]), axis=1)
    df["FAVÖK Marj"] = df.apply(lambda r: favok_marj(r["FAVÖK"], r["Gelir"]), axis=1)
    df["Borç/Özkaynak"] = df.apply(lambda r: borc_ozkaynak(r["Toplam Borç"], r["Özkaynak"]), axis=1)
    df["Cari Oran"] = df.apply(lambda r: cari_oran(r.get("Dönen Varlıklar"), r.get("Kısa Vadeli Yükümlülük")), axis=1)
    df["F/K"] = df.apply(lambda r: fk(r["Yıl Sonu Fiyat"], r["EPS"]), axis=1)
    df["PD/DD"] = df.apply(lambda r: pddd(r["Yıl Sonu Fiyat"], r["BVPS"]), axis=1)
    return df


def _build_from_live(kod: str) -> tuple[pd.DataFrame | None, str, str | None]:
    try:
        import yfinance as yf

        t = yf.Ticker(kod + ".IS")
        fin = t.financials
        bal = t.balance_sheet
        cash = t.cashflow
        hist = t.history(period="10y", auto_adjust=False)
        info = _safe_get_info(t)

        if (fin is None or fin.empty) and (bal is None or bal.empty) and (cash is None or cash.empty):
            return None, "erişilemiyor", "Yıllık finansal tablo verisi alınamadı."

        year_sets = []
        for frame in [fin, bal, cash]:
            if frame is not None and not frame.empty:
                years = [str(pd.to_datetime(c).year) for c in frame.columns if not pd.isna(pd.to_datetime(c, errors="coerce"))]
                year_sets.append(set(years))
        years = sorted(set().union(*year_sets)) if year_sets else []
        years = years[-6:]
        if len(years) == 0:
            return None, "erişilemiyor", "Yıllık kolon bulunamadı."

        rows = {k: _to_year_series(_pick_row(fin, FIELD_ALIASES[k])) for k in ["Net Kâr", "Gelir", "Brüt Kâr", "Faaliyet Kârı", "FAVÖK"]}
        rows.update({k: _to_year_series(_pick_row(bal, FIELD_ALIASES[k])) for k in ["Toplam Varlık", "Özkaynak", "Toplam Borç", "Nakit", "Dönen Varlıklar", "Kısa Vadeli Yükümlülük"]})
        rows["Serbest Nakit Akışı"] = _to_year_series(_pick_row(cash, FIELD_ALIASES["Serbest Nakit Akışı"]))

        shares = None
        for key in SHARE_KEYS:
            if key in info and info.get(key) is not None:
                shares = float(info.get(key))
                break

        close = hist["Close"] if hist is not None and not hist.empty and "Close" in hist else pd.Series(dtype=float)

        out_rows = []
        for y in years:
            dt = pd.Timestamp(year=int(y), month=12, day=31)
            price = _year_end_price(close, dt)
            out_rows.append(
                {
                    "Yıl": y,
                    "Net Kâr": rows["Net Kâr"].get(y),
                    "Gelir": rows["Gelir"].get(y),
                    "Brüt Kâr": rows["Brüt Kâr"].get(y),
                    "Faaliyet Kârı": rows["Faaliyet Kârı"].get(y),
                    "FAVÖK": rows["FAVÖK"].get(y),
                    "Toplam Varlık": rows["Toplam Varlık"].get(y),
                    "Özkaynak": rows["Özkaynak"].get(y),
                    "Toplam Borç": rows["Toplam Borç"].get(y),
                    "Nakit": rows["Nakit"].get(y),
                    "Serbest Nakit Akışı": rows["Serbest Nakit Akışı"].get(y),
                    "Dolaşımdaki Pay": shares,
                    "Dönen Varlıklar": rows["Dönen Varlıklar"].get(y),
                    "Kısa Vadeli Yükümlülük": rows["Kısa Vadeli Yükümlülük"].get(y),
                    "Yıl Sonu Fiyat": price,
                }
            )

        df = pd.DataFrame(out_rows).sort_values("Yıl")

        # En az 3 yıl hedeflenir; veri azsa eldeki veri döndürülür ama uyarı ile.
        if len(df) > 6:
            df = df.tail(6)

        df = _compute(df)
        df.attrs["demo"] = False

        warn = None
        if len(df) < 5:
            warn = f"yfinance yıllık veri olarak {len(df)} yıl sağlıyor; 5. yıl için resmî kaynak (KAP/MKK) gerekir."
        if len(df) < 3:
            extra = " En az 3 yıl hedefi için veriniz yetersiz olabilir."
            warn = (warn or "") + extra

        return df, "yfinance", warn
    except Exception:
        return None, "erişilemiyor", "Yıllık bilanço verisi alınırken ağ/veri hatası oluştu."


def finansallari_getir(kod: str) -> tuple[pd.DataFrame | None, str, str | None]:
    kod = normalize_symbol(kod)
    now = time.time()

    if kod in _CACHE and now - _CACHE[kod][0] <= CACHE_TTL:
        return _CACHE[kod][1]

    if os.environ.get("BIST_DEMO") == "1":
        df = demo_fundamentals(kod, years=5)
        df = _compute(df)
        df.attrs["demo"] = True
        result = (df, "demo", "Demo modunda sentetik 5 yıllık finansal veri gösteriliyor.")
        _CACHE[kod] = (now, result)
        return result

    result = _build_from_live(kod)
    _CACHE[kod] = (now, result)
    return result
