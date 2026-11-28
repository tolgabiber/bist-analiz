"""Sektör evreni ve sektör medyanı hesaplama katmanı.

Canlı modda tek kaynak yfinance'tir: data/bist_evren.py'deki kodlar için ``info["sector"]``
peş peşe (paralel değil) çekilir, sektör başına en fazla 10 kod tutulur ve sonuçlar
TTL=3600 sn önbelleğe alınır. ``BIST_DEMO=1`` modunda ise tamamen çevrimdışı,
deterministik (md5 tohumlu) sentetik değerler üretilir ve ``demo=True`` işaretlenir.
Hesaplanamayan hiçbir değer uydurulmaz; None döner ve arayüzde "—" gösterilir.
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import Callable

import numpy as np
import pandas as pd

from data.bist_evren import UNIVERSES
from utils.formatting import normalize_symbol, tr

CACHE_TTL = 3600
MAX_KOD_SEKTOR = 10
TIMEOUT_SN = 5.0
MIN_ORNEK = 3  # medyan için gereken en az eş hisse sayısı

VARSAYILAN_METRIKLER = ["trailingPE", "priceToBook", "returnOnEquity"]
TUM_METRIKLER = ["trailingPE", "priceToBook", "returnOnEquity", "profitMargins", "returnOnAssets"]

# yfinance sektör adı varyantları -> kanonik İngilizce ad
_SEKTOR_VARYANT = {
    "financial services": "Financial Services",
    "financial": "Financial Services",
    "financials": "Financial Services",
    "finance": "Financial Services",
    "banks": "Financial Services",
    "technology": "Technology",
    "information technology": "Technology",
    "industrials": "Industrials",
    "industrial": "Industrials",
    "consumer defensive": "Consumer Defensive",
    "consumer staples": "Consumer Defensive",
    "consumer cyclical": "Consumer Cyclical",
    "consumer discretionary": "Consumer Cyclical",
    "energy": "Energy",
    "basic materials": "Basic Materials",
    "materials": "Basic Materials",
    "real estate": "Real Estate",
    "healthcare": "Healthcare",
    "health care": "Healthcare",
    "communication services": "Communication Services",
    "telecommunication services": "Communication Services",
    "telecommunications": "Communication Services",
    "utilities": "Utilities",
}

SEKTOR_TR = {
    "Financial Services": "Finansal Hizmetler",
    "Technology": "Teknoloji",
    "Industrials": "Sanayi",
    "Consumer Defensive": "Temel Tüketim",
    "Consumer Cyclical": "Dayanıklı Tüketim",
    "Energy": "Enerji",
    "Basic Materials": "Temel Malzemeler",
    "Real Estate": "Gayrimenkul",
    "Healthcare": "Sağlık",
    "Communication Services": "İletişim Hizmetleri",
    "Utilities": "Elektrik ve Altyapı Hizmetleri",
}
_TR_TO_EN = {v.lower(): k for k, v in SEKTOR_TR.items()}


def sektor_normalize(sektor: str | None) -> str | None:
    """Herhangi bir İngilizce/Türkçe sektör adını kanonik İngilizce ada çevirir."""
    if not sektor or not isinstance(sektor, str):
        return None
    s = sektor.strip()
    if not s or s == "—":
        return None
    low = s.lower()
    if low in _SEKTOR_VARYANT:
        return _SEKTOR_VARYANT[low]
    if low in _TR_TO_EN:
        return _TR_TO_EN[low]
    return s  # bilinmeyen sektör: olduğu gibi tut


def sektor_adi_tr(sektor: str | None) -> str:
    """yfinance sektör adını Türkçe görüntü adına çevirir; yoksa '—'."""
    kanon = sektor_normalize(sektor)
    if kanon is None:
        return "—"
    return SEKTOR_TR.get(kanon, kanon)


def _float_or_none(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if np.isnan(f) or np.isinf(f):
        return None
    return f


def istatistik_hesapla(degerler: list[float | None]) -> dict:
    """None/NaN değerleri atlayıp medyan, ortalama, min, max ve örnek sayısı döndürür."""
    s = pd.Series([_float_or_none(v) for v in degerler], dtype="float64").dropna()
    if len(s) < MIN_ORNEK:
        return {"medyan": None, "ortalama": None, "min": None, "max": None, "n": int(len(s))}
    return {
        "medyan": float(s.median()),
        "ortalama": float(s.mean()),
        "min": float(s.min()),
        "max": float(s.max()),
        "n": int(len(s)),
    }


def tum_evren_kodlari() -> list[str]:
    seen: list[str] = []
    for kodlar in UNIVERSES.values():
        for k in kodlar:
            if k not in seen:
                seen.append(k)
    return seen


# --------------------------------------------------------------------------- canlı adaptör
class SektorEvrenAdapter:
    """yfinance tabanlı sektör evreni (peş peşe çekim, 5 sn timeout, TTL=3600 önbellek)."""

    demo = False
    kaynak = "yfinance"

    def __init__(
        self,
        kodlar: list[str] | None = None,
        ttl: int = CACHE_TTL,
        max_kod: int = MAX_KOD_SEKTOR,
        timeout: float = TIMEOUT_SN,
        info_getter: Callable[[str], dict] | None = None,
    ):
        self.kodlar = kodlar or tum_evren_kodlari()
        self.ttl = ttl
        self.max_kod = max_kod
        self.timeout = timeout
        self._info_getter = info_getter or self._yf_info
        self._info_cache: dict[str, tuple[float, dict]] = {}
        self._harita: dict[str, list[str]] | None = None
        self._harita_zaman = 0.0
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.ilerleme = 0.0
        self.hata_sayisi = 0

    @staticmethod
    def _yf_info(kod: str) -> dict:
        import yfinance as yf

        return yf.Ticker(kod + ".IS").info or {}

    def _info(self, kod: str) -> dict:
        kod = normalize_symbol(kod)
        now = time.time()
        cached = self._info_cache.get(kod)
        if cached and now - cached[0] <= self.ttl:
            return cached[1]
        info: dict = {}
        ex = ThreadPoolExecutor(max_workers=1)
        try:
            info = ex.submit(self._info_getter, kod).result(timeout=self.timeout) or {}
        except FuturesTimeout:
            self.hata_sayisi += 1
        except Exception:
            self.hata_sayisi += 1
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        self._info_cache[kod] = (now, info)
        return info

    def hisse_bilgisi(self, kod: str) -> dict:
        return self._info(kod)

    def kod_sektoru(self, kod: str) -> str | None:
        return sektor_normalize(self._info(kod).get("sector"))

    def harita_gecerli(self) -> bool:
        return self._harita is not None and time.time() - self._harita_zaman <= self.ttl

    def hazir_mi(self) -> bool:
        return self.harita_gecerli()

    def sektor_haritasi(self, progress_cb: Callable[[float, str], None] | None = None) -> dict[str, list[str]]:
        """Sektör -> kod listesi (sektör başına en fazla ``max_kod``)."""
        if self.harita_gecerli():
            return self._harita  # type: ignore[return-value]
        with self._lock:
            if self.harita_gecerli():
                return self._harita  # type: ignore[return-value]
            harita: dict[str, list[str]] = {}
            toplam = max(len(self.kodlar), 1)
            for i, kod in enumerate(self.kodlar, start=1):  # peş peşe, paralel değil
                sektor = self.kod_sektoru(kod)
                if sektor:
                    liste = harita.setdefault(sektor, [])
                    if len(liste) < self.max_kod:
                        liste.append(kod)
                self.ilerleme = i / toplam
                if progress_cb:
                    progress_cb(self.ilerleme, f"{i}/{toplam} sektör bilgisi: {kod}")
            self._harita = harita
            self._harita_zaman = time.time()
            return harita

    def arkaplanda_baslat(self) -> None:
        """Sektör evrenini arka plan iş parçacığında hesaplar (kullanıcı beklemez)."""
        if self.harita_gecerli() or (self._thread and self._thread.is_alive()):
            return
        self.ilerleme = 0.0
        self._thread = threading.Thread(target=self.sektor_haritasi, daemon=True)
        self._thread.start()

    def sektor_kodlari(self, sektor: str | None) -> list[str]:
        kanon = sektor_normalize(sektor)
        if kanon is None:
            return []
        return list(self.sektor_haritasi().get(kanon, []))

    def metrik_degerleri(self, kod: str, metrikler: list[str]) -> dict[str, float | None]:
        info = self._info(kod)
        return {m: _float_or_none(info.get(m)) for m in metrikler}


# --------------------------------------------------------------------------- demo adaptör
# Demo sektör sınıflandırması (yalnızca BIST_DEMO=1 için; finansal değer içermez)
DEMO_KOD_SEKTOR = {
    **{k: "Financial Services" for k in ["AKBNK", "GARAN", "ISCTR", "YKBNK", "HALKB", "VAKBN", "ANSGR", "SAHOL"]},
    **{k: "Real Estate" for k in ["EKGYO", "AKFGY", "ISGYO"]},
    **{k: "Industrials" for k in ["ALARK", "ASELS", "ENKAI", "KCHOL", "PGSUS", "THYAO", "TAVHL", "TKFEN", "OTKAR",
                                   "KARSN", "DOHOL", "AGHOL", "GLYHO", "GESAN", "ASTOR", "BORLS"]},
    **{k: "Technology" for k in ["ARDYZ", "KONTR", "SMRTG", "YEOTK", "ODINE", "ALFAS"]},
    **{k: "Consumer Cyclical" for k in ["ARCLK", "FROTO", "TOASO", "DOAS", "MAVI", "VESBE", "VESTL", "BRISA",
                                         "TABGD", "EGEEN"]},
    **{k: "Consumer Defensive" for k in ["BIMAS", "MGROS", "SOKM", "ULKER", "CCOLA", "AEFES"]},
    **{k: "Basic Materials" for k in ["EREGL", "KRDMD", "KOZAL", "SASA", "PETKM", "GUBRF", "HEKTS", "SISE", "OYAKC",
                                       "AKCNS", "CIMSA", "AKSA", "BRSAN", "TEZOL", "QUAGR"]},
    **{k: "Energy" for k in ["TUPRS", "ENERY", "CWENE", "AYDEM", "CANTE"]},
    **{k: "Utilities" for k in ["AKFYE", "ENJSA", "ODAS", "ZOREN"]},
    **{k: "Healthcare" for k in ["ECILC", "GENIL", "MPARK", "SELEC"]},
    **{k: "Communication Services" for k in ["TCELL", "TTKOM"]},
}

# Sentetik demo profili: (merkez, yayılım) — F/K, PD/DD, ROE, net marj, ROA
DEMO_SEKTOR_PROFIL = {
    "Financial Services": {"trailingPE": (6.0, 1.2), "priceToBook": (1.3, 0.3), "returnOnEquity": (0.28, 0.06),
                           "profitMargins": (0.22, 0.05), "returnOnAssets": (0.03, 0.008)},
    "Energy": {"trailingPE": (12.0, 2.0), "priceToBook": (1.8, 0.4), "returnOnEquity": (0.16, 0.05),
               "profitMargins": (0.07, 0.02), "returnOnAssets": (0.07, 0.02)},
    "Technology": {"trailingPE": (25.0, 4.0), "priceToBook": (4.5, 1.0), "returnOnEquity": (0.20, 0.06),
                   "profitMargins": (0.10, 0.03), "returnOnAssets": (0.09, 0.03)},
    "Industrials": {"trailingPE": (14.0, 3.0), "priceToBook": (2.2, 0.5), "returnOnEquity": (0.18, 0.05),
                    "profitMargins": (0.09, 0.03), "returnOnAssets": (0.07, 0.02)},
    "Consumer Defensive": {"trailingPE": (16.0, 3.0), "priceToBook": (3.0, 0.7), "returnOnEquity": (0.22, 0.05),
                           "profitMargins": (0.05, 0.015), "returnOnAssets": (0.08, 0.02)},
    "Consumer Cyclical": {"trailingPE": (11.0, 2.5), "priceToBook": (2.0, 0.5), "returnOnEquity": (0.20, 0.06),
                          "profitMargins": (0.07, 0.02), "returnOnAssets": (0.07, 0.02)},
    "Basic Materials": {"trailingPE": (13.0, 3.0), "priceToBook": (1.5, 0.4), "returnOnEquity": (0.12, 0.05),
                        "profitMargins": (0.08, 0.03), "returnOnAssets": (0.06, 0.02)},
    "Real Estate": {"trailingPE": (9.0, 2.0), "priceToBook": (0.9, 0.2), "returnOnEquity": (0.12, 0.04),
                    "profitMargins": (0.30, 0.08), "returnOnAssets": (0.05, 0.015)},
    "Healthcare": {"trailingPE": (18.0, 3.5), "priceToBook": (3.2, 0.7), "returnOnEquity": (0.20, 0.05),
                   "profitMargins": (0.12, 0.03), "returnOnAssets": (0.09, 0.02)},
    "Communication Services": {"trailingPE": (10.0, 2.0), "priceToBook": (1.6, 0.4), "returnOnEquity": (0.17, 0.04),
                               "profitMargins": (0.11, 0.03), "returnOnAssets": (0.06, 0.015)},
    "Utilities": {"trailingPE": (9.0, 2.0), "priceToBook": (1.2, 0.3), "returnOnEquity": (0.13, 0.04),
                  "profitMargins": (0.10, 0.03), "returnOnAssets": (0.05, 0.015)},
}
DEMO_SEKTORLER = list(DEMO_SEKTOR_PROFIL.keys())


def _md5_int(text: str) -> int:
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)


def demo_sektor(kod: str) -> str:
    """Demo modunda bir kodun sektörü (listede yoksa md5 ile deterministik atanır)."""
    kod = normalize_symbol(kod)
    if kod in DEMO_KOD_SEKTOR:
        return DEMO_KOD_SEKTOR[kod]
    return DEMO_SEKTORLER[_md5_int(kod) % len(DEMO_SEKTORLER)]


class DemoSektorAdapter:
    """BIST_DEMO=1 için deterministik sentetik sektör verisi (DEMO VERİ)."""

    demo = True
    kaynak = "demo"
    ilerleme = 1.0
    hata_sayisi = 0

    def __init__(self, max_kod: int = MAX_KOD_SEKTOR):
        self.max_kod = max_kod

    def hazir_mi(self) -> bool:
        return True

    def arkaplanda_baslat(self) -> None:
        return None

    def kod_sektoru(self, kod: str) -> str | None:
        return demo_sektor(kod)

    def sektor_haritasi(self, progress_cb=None) -> dict[str, list[str]]:
        harita: dict[str, list[str]] = {}
        for kod in tum_evren_kodlari():
            liste = harita.setdefault(demo_sektor(kod), [])
            if len(liste) < self.max_kod:
                liste.append(kod)
        if progress_cb:
            progress_cb(1.0, "Demo sektör evreni hazır")
        return harita

    def sektor_kodlari(self, sektor: str | None) -> list[str]:
        kanon = sektor_normalize(sektor)
        if kanon is None:
            return []
        return list(self.sektor_haritasi().get(kanon, []))

    def hisse_bilgisi(self, kod: str) -> dict:
        """Hedef hissenin kendi değerleri: Analiz Kartı ile tutarlı demo info."""
        from data.fetcher import _demo_info

        return _demo_info(normalize_symbol(kod))

    def metrik_degerleri(self, kod: str, metrikler: list[str]) -> dict[str, float | None]:
        """Eş hisse için sektör profilinden sabit tohumlu sentetik değer üretir."""
        sektor = demo_sektor(kod)
        profil = DEMO_SEKTOR_PROFIL.get(sektor, DEMO_SEKTOR_PROFIL["Industrials"])
        rng = np.random.default_rng(_md5_int(f"{sektor}|{normalize_symbol(kod)}"))
        out: dict[str, float | None] = {}
        for m in TUM_METRIKLER:
            merkez, yayilim = profil[m]
            v = float(rng.normal(merkez, yayilim))
            if m in ("trailingPE", "priceToBook"):
                v = max(v, merkez * 0.3)
            out[m] = round(v, 4)
        return {m: out.get(m) for m in metrikler}


# --------------------------------------------------------------------------- servis fonksiyonları
_CANLI_ADAPTER: SektorEvrenAdapter | None = None


def is_demo_mode() -> bool:
    return os.environ.get("BIST_DEMO") == "1"


def get_adapter():
    """Demo modunda DemoSektorAdapter, aksi halde süreç boyu tek SektorEvrenAdapter."""
    global _CANLI_ADAPTER
    if is_demo_mode():
        return DemoSektorAdapter()
    if _CANLI_ADAPTER is None:
        _CANLI_ADAPTER = SektorEvrenAdapter()
    return _CANLI_ADAPTER


def sektor_metrikleri(sektor: str, metrikler: list[str] | None = None, adapter=None, haric: str | None = None) -> dict:
    """Sektördeki (en fazla 10) hisse için metrik istatistikleri.

    Dönüş: {metrik: {"medyan","ortalama","min","max","n"}}. Yetersiz veride değerler None.
    ``haric`` verilirse o kod eş grup hesabından çıkarılır.
    """
    metrikler = metrikler or list(VARSAYILAN_METRIKLER)
    adapter = adapter or get_adapter()
    haric_n = normalize_symbol(haric) if haric else None
    kodlar = [k for k in adapter.sektor_kodlari(sektor)[:MAX_KOD_SEKTOR] if k != haric_n]
    ham: dict[str, list[float | None]] = {m: [] for m in metrikler}
    for kod in kodlar:
        degerler = adapter.metrik_degerleri(kod, metrikler)
        for m in metrikler:
            ham[m].append(degerler.get(m))
    return {m: istatistik_hesapla(ham[m]) for m in metrikler}


def sektor_karsilastirma_paketi(kod: str, metrikler: list[str] | None = None, adapter=None, bekle: bool = True) -> dict:
    """Arayüz için tüm sektör karşılaştırma bilgisini tek sözlükte toplar."""
    from analysis.sector_compare import METRIK_TANIM, konumlama_etiketi, metrik_aciklamasi

    metrikler = metrikler or list(TUM_METRIKLER)
    adapter = adapter or get_adapter()
    kod = normalize_symbol(kod)
    paket = {
        "kod": kod, "sektor": None, "sektor_tr": "—", "kodlar": [], "istatistik": {}, "medyan": {},
        "hisse": {m: None for m in metrikler}, "hikmet": {}, "kaynak": "Demo" if adapter.demo else "yfinance",
        "demo": bool(adapter.demo), "uyari": None, "hazir": True,
    }

    try:
        info = adapter.hisse_bilgisi(kod) or {}
    except Exception:
        info = {}
    paket["hisse"] = {m: _float_or_none(info.get(m)) for m in metrikler}
    sektor = sektor_normalize(info.get("sector"))
    if sektor is None:
        paket["uyari"] = "Bu hissenin sektör bilgisi yfinance'ten alınamadı; sektör karşılaştırması yapılamıyor (—)."
        return paket
    paket["sektor"], paket["sektor_tr"] = sektor, sektor_adi_tr(sektor)

    if not adapter.demo and not adapter.hazir_mi() and not bekle:
        adapter.arkaplanda_baslat()
        paket["hazir"] = False
        paket["uyari"] = "Sektör evreni arka planda hesaplanıyor; birkaç dakika sonra sayfayı yenileyin."
        return paket

    try:
        paket["kodlar"] = adapter.sektor_kodlari(sektor)
        istat = sektor_metrikleri(sektor, metrikler, adapter=adapter, haric=kod)
    except Exception:
        istat = {m: istatistik_hesapla([]) for m in metrikler}
    paket["istatistik"] = istat
    paket["medyan"] = {m: istat[m]["medyan"] for m in metrikler}

    for m in metrikler:
        tanim = METRIK_TANIM[m]
        h, med = paket["hisse"][m], paket["medyan"][m]
        etiket = konumlama_etiketi(h, med, yuksek_iyi=tanim["yuksek_iyi"])
        oran = (h / med) if (h is not None and med not in (None, 0)) else None
        paket["hikmet"][m] = {"etiket": etiket, "oran": oran, "aciklama": metrik_aciklamasi(m, h, med)}

    if all(v is None for v in paket["medyan"].values()):
        paket["uyari"] = (
            f"{paket['sektor_tr']} sektöründe medyan hesaplamak için yeterli veri yok "
            f"(en az {MIN_ORNEK} eş hisse gerekir); değerler '—' olarak gösteriliyor."
        )
    return paket


def hisse_sektor_karsilastir(kod: str, adapter=None):
    """(sektor, medyan_dict, hikmet_dict, kaynak_etiketi, uyari) döndürür."""
    p = sektor_karsilastirma_paketi(kod, metrikler=list(VARSAYILAN_METRIKLER), adapter=adapter)
    hikmet = {m: v["aciklama"] for m, v in p["hikmet"].items()}
    return (p["sektor_tr"] if p["sektor"] else "—"), p["medyan"], hikmet, p["kaynak"], p["uyari"]


__all__ = [
    "SektorEvrenAdapter", "DemoSektorAdapter", "SEKTOR_TR", "sektor_adi_tr", "sektor_normalize",
    "sektor_metrikleri", "hisse_sektor_karsilastir", "sektor_karsilastirma_paketi", "get_adapter",
    "istatistik_hesapla", "demo_sektor", "tr",
]
