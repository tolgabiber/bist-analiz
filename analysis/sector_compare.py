"""Hissenin sektör medyanına göre konumlanması (saf fonksiyonlar, ağ erişimi yok)."""
from __future__ import annotations

import math

import pandas as pd

from utils.formatting import tr

METRIK_TANIM = {
    "trailingPE": {"ad": "F/K", "yuzde": False, "yuksek_iyi": False},
    "priceToBook": {"ad": "PD/DD", "yuzde": False, "yuksek_iyi": False},
    "returnOnEquity": {"ad": "ROE", "yuzde": True, "yuksek_iyi": True},
    "profitMargins": {"ad": "Net Marj", "yuzde": True, "yuksek_iyi": True},
    "returnOnAssets": {"ad": "ROA", "yuzde": True, "yuksek_iyi": True},
}
RADAR_METRIKLERI = ["trailingPE", "priceToBook", "returnOnEquity", "profitMargins", "returnOnAssets"]
OZET_METRIKLERI = ["trailingPE", "priceToBook", "returnOnEquity"]

ETIKET_RENK = {
    "Ucuz": "#16a34a",
    "Güçlü": "#16a34a",
    "Nötr": "#6b7280",
    "Pahalı": "#dc2626",
    "Zayıf": "#dc2626",
    "Negatif": "#b45309",
    "—": "#6b7280",
}


def _gecerli(x) -> bool:
    if x is None:
        return False
    try:
        return not math.isnan(float(x)) and not math.isinf(float(x))
    except (TypeError, ValueError):
        return False


def konumlama_etiketi(hisse_deger, medyan, esik: float = 0.20, yuksek_iyi: bool = False) -> str:
    """Hisse değerini sektör medyanına göre etiketler.

    Değerleme metrikleri (F/K, PD/DD; düşük = ucuz):
      oran <= 1-esik -> "Ucuz", oran >= 1+esik -> "Pahalı", arası "Nötr".
    Kârlılık metrikleri (``yuksek_iyi=True``; ROE vb.): "Güçlü" / "Nötr" / "Zayıf".
    Özel durumlar: hisse değeri negatif/sıfır -> "Negatif" (ör. zarar eden şirketin F/K'sı);
    veri yoksa ya da medyan <= 0 ise "—".
    """
    if not _gecerli(hisse_deger) or not _gecerli(medyan):
        return "—"
    h, m = float(hisse_deger), float(medyan)
    if m <= 0:
        return "—"
    if h <= 0:
        return "Negatif"
    oran = h / m
    if yuksek_iyi:
        if oran >= 1 + esik:
            return "Güçlü"
        if oran <= 1 - esik:
            return "Zayıf"
        return "Nötr"
    if oran <= 1 - esik:
        return "Ucuz"
    if oran >= 1 + esik:
        return "Pahalı"
    return "Nötr"


def etiket_rengi(etiket: str) -> str:
    return ETIKET_RENK.get(etiket, "#6b7280")


def radar_verileri(hisse_dict: dict, medyan_dict: dict, metrikler: list[str] | None = None):
    """Radar için normalize seriler: hisse/medyan (medyan = 1,0).

    Hesaplanamayan metrikler (veri yok, medyan <= 0) her iki seride NaN olur.
    Negatif hisse değerleri 0'a, aşırı uçlar 3'e kırpılır (grafik okunabilirliği için).
    """
    metrikler = metrikler or RADAR_METRIKLERI
    hisse_vals, medyan_vals = [], []
    for m in metrikler:
        h, med = hisse_dict.get(m), medyan_dict.get(m)
        if not _gecerli(h) or not _gecerli(med) or float(med) <= 0:
            hisse_vals.append(float("nan"))
            medyan_vals.append(float("nan"))
            continue
        hisse_vals.append(min(max(float(h) / float(med), 0.0), 3.0))
        medyan_vals.append(1.0)
    return pd.Series(hisse_vals, index=metrikler, dtype="float64"), pd.Series(medyan_vals, index=metrikler, dtype="float64")


def deger_metni(metrik: str, deger) -> str:
    if not _gecerli(deger):
        return "—"
    if METRIK_TANIM.get(metrik, {}).get("yuzde"):
        return f"%{tr(float(deger) * 100, 1)}"
    return tr(float(deger), 1)


def metrik_aciklamasi(metrik: str, hisse_deger, medyan) -> str:
    """Tek metrik için Türkçe açıklama (ör. 'F/K sektör medyanının %35 altında')."""
    tanim = METRIK_TANIM[metrik]
    ad = tanim["ad"]
    if not _gecerli(medyan):
        return f"{ad} için sektör medyanı hesaplanamadı (—)."
    if not _gecerli(hisse_deger):
        return f"Hissenin {ad} değeri yok (—); karşılaştırma yapılamadı."
    h, m = float(hisse_deger), float(medyan)
    hs, ms = deger_metni(metrik, h), deger_metni(metrik, m)
    if not tanim["yuksek_iyi"] and h <= 0:
        return f"{ad} negatif ({hs}); şirket zarar ettiği için medyanla ({ms}) kıyas anlamlı değil."
    if tanim["yuzde"]:
        fark = (h - m) * 100
        if abs(fark) < 0.05:
            return f"{ad} {hs} ile sektör medyanıyla ({ms}) aynı seviyede."
        yon = "üzerinde" if fark > 0 else "altında"
        return f"{ad} {hs} ile sektör medyanının ({ms}) {tr(abs(fark), 1)} puan {yon}."
    if m <= 0:
        return f"{ad} sektör medyanı pozitif olmadığından kıyas anlamlı değil."
    fark_yuzde = (h / m - 1) * 100
    if abs(fark_yuzde) < 1:
        return f"{ad} {hs} ile sektör medyanıyla ({ms}) hemen hemen aynı."
    yon = "üzerinde" if fark_yuzde > 0 else "altında"
    return f"{ad} {hs} ile sektör medyanının ({ms}) %{tr(abs(fark_yuzde), 0)} {yon}."


def karsilastirma_ozeti(hisse_dict: dict, medyan_dict: dict, kod: str | None = None, metrikler: list[str] | None = None) -> str:
    """Tek paragraf Türkçe özet. Örn: 'THYAO hissesinin F/K 7,2 ile sektör medyanının (10,4) %31 altında; ...'."""
    metrikler = metrikler or [m for m in OZET_METRIKLERI if m in hisse_dict or m in medyan_dict]
    parcalar = []
    for m in metrikler:
        if m not in METRIK_TANIM:
            continue
        cumle = metrik_aciklamasi(m, hisse_dict.get(m), medyan_dict.get(m)).rstrip(".")
        parcalar.append(cumle)
    if not parcalar or all(_gecerli(medyan_dict.get(m)) is False for m in metrikler):
        return "Sektör karşılaştırması için yeterli veri yok (—)."
    giris = f"{kod} hissesinde " if kod else ""
    return giris + "; ".join(parcalar) + "."
