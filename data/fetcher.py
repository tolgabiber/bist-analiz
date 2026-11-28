import hashlib
import os
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from data.sector import demo_sektor
from utils.formatting import normalize_symbol


@dataclass
class FetchResult:
    symbol: str
    df: pd.DataFrame | None
    info: dict
    benchmark: pd.Series | None
    source: str
    error_type: str | None = None
    message: str | None = None


_CACHE: dict[tuple[str, str], tuple[float, FetchResult]] = {}
_LAST_SUCCESS: dict[str, FetchResult] = {}


def is_demo_mode() -> bool:
    return os.environ.get("BIST_DEMO") == "1"


def _seed(symbol: str) -> int:
    digest = hashlib.md5(symbol.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _demo_info(symbol: str) -> dict:
    return {
        "longName": f"{symbol} Demo A.Ş.",
        "shortName": f"{symbol} Demo",
        "sector": demo_sektor(symbol),
        "marketCap": float(10e9 + (_seed(symbol) % 90) * 1e9),
        "trailingPE": round(5 + (_seed(symbol) % 220) / 10, 2),
        "priceToBook": round(0.8 + (_seed(symbol) % 300) / 100, 2),
        "enterpriseToEbitda": round(2 + (_seed(symbol) % 150) / 10, 2),
        "returnOnEquity": ((_seed(symbol) % 60) - 10) / 100,
        "profitMargins": ((_seed(symbol) % 45) - 8) / 100,
        "returnOnAssets": round((((_seed(symbol) % 60) - 10) / 100) * 0.35, 4),
        "debtToEquity": round((_seed(symbol) % 300), 2),
        "freeCashflow": float(((_seed(symbol) % 1500) - 400) * 1e6),
        "beta": round(0.5 + (_seed(symbol) % 120) / 100, 2),
    }


def generate_demo_data(symbol: str, periods: int = 520) -> tuple[pd.DataFrame, dict, pd.Series]:
    rng = np.random.default_rng(_seed(symbol))
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=periods)
    trend_up = (_seed(symbol) % 2) == 0
    base = 40 + (_seed(symbol) % 260)
    slope = 0.0012 if trend_up else -0.0006
    noise = rng.normal(0, 0.015, periods)
    drift = np.cumsum(noise + slope)
    close = base * np.exp(drift)
    open_ = close * (1 + rng.normal(0, 0.006, periods))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.008, periods)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.008, periods)))
    volume = rng.integers(300_000, 8_000_000, periods).astype(float)
    dividends = np.zeros(periods)
    if periods > 130:
        dividends[-120] = round(base * 0.03, 2)

    df = pd.DataFrame(
        {
            "Open": open_,
            "High": high,
            "Low": low,
            "Close": close,
            "Volume": volume,
            "Dividends": dividends,
        },
        index=idx,
    )

    bench_noise = rng.normal(0, 0.01, periods)
    benchmark = pd.Series(9000 * np.exp(np.cumsum(bench_noise + 0.0005)), index=idx, name="XU100")
    return df, _demo_info(symbol), benchmark


def _normalize_index(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if getattr(out.index, "tz", None) is not None:
        out.index = out.index.tz_localize(None)
    return out


def fetch_symbol(symbol: str, period: str = "2y", ttl: int = 900, timeout: int = 12) -> FetchResult:
    symbol = normalize_symbol(symbol)
    cache_key = (symbol, period)
    now = time.time()

    if cache_key in _CACHE and now - _CACHE[cache_key][0] <= ttl:
        return _CACHE[cache_key][1]

    if is_demo_mode():
        df, info, benchmark = generate_demo_data(symbol)
        result = FetchResult(symbol=symbol, df=df, info=info, benchmark=benchmark, source="demo")
        _CACHE[cache_key] = (now, result)
        _LAST_SUCCESS[symbol] = result
        return result

    try:
        import yfinance as yf

        ticker = yf.Ticker(symbol + ".IS")
        df = ticker.history(period=period, auto_adjust=False, timeout=timeout)
        if df is None or df.empty:
            msg = "Veri bulunamadı. Hisse kodunu kontrol edin."
            if symbol in _LAST_SUCCESS:
                fallback = _LAST_SUCCESS[symbol]
                fallback.message = f"{msg} Son başarılı önbellek verisi gösteriliyor."
                fallback.error_type = "no_data"
                return fallback
            return FetchResult(symbol, None, {}, None, "live", "no_data", msg)

        df = _normalize_index(df).dropna(subset=["Close"])
        try:
            info = ticker.info or {}
        except Exception:
            info = {}

        try:
            benchmark = yf.Ticker("XU100.IS").history(period=period, auto_adjust=False, timeout=timeout)["Close"]
            if getattr(benchmark.index, "tz", None) is not None:
                benchmark.index = benchmark.index.tz_localize(None)
        except Exception:
            benchmark = None

        result = FetchResult(symbol=symbol, df=df, info=info, benchmark=benchmark, source="live")
        _CACHE[cache_key] = (now, result)
        _LAST_SUCCESS[symbol] = result
        return result

    except Exception as exc:
        emsg = str(exc).lower()
        if "timed out" in emsg or "timeout" in emsg:
            e_type = "network_timeout"
            msg = "Ağ zaman aşımı oluştu."
        elif "not found" in emsg or "404" in emsg:
            e_type = "invalid_symbol"
            msg = "Hisse kodu hatalı görünüyor."
        else:
            e_type = "network_error"
            msg = "Ağ/veri sağlayıcı hatası oluştu."

        if symbol in _LAST_SUCCESS:
            fallback = _LAST_SUCCESS[symbol]
            fallback.message = f"{msg} Son başarılı önbellek verisi gösteriliyor."
            fallback.error_type = e_type
            return fallback
        return FetchResult(symbol, None, {}, None, "live", e_type, f"{msg} Lütfen tekrar deneyin.")


def fetch_many(symbols: list[str], period: str = "2y", ttl: int = 900, progress_callback=None) -> dict[str, FetchResult]:
    out: dict[str, FetchResult] = {}
    total = max(len(symbols), 1)
    for i, sym in enumerate(symbols, start=1):
        out[sym] = fetch_symbol(sym, period=period, ttl=ttl)
        if progress_callback:
            progress_callback(i / total, f"{i}/{total} işleniyor: {sym}")
    return out
