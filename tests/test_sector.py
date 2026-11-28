import math

import pytest

from analysis.sector_compare import karsilastirma_ozeti, konumlama_etiketi, metrik_aciklamasi, radar_verileri
from data.sector import (
    DEMO_SEKTORLER,
    DemoSektorAdapter,
    SEKTOR_TR,
    SektorEvrenAdapter,
    hisse_sektor_karsilastir,
    istatistik_hesapla,
    sektor_adi_tr,
    sektor_karsilastirma_paketi,
    sektor_metrikleri,
    sektor_normalize,
)
from ui.charts import sektor_barchart, sektor_radar


# ---------------------------------------------------------------- konumlama_etiketi
def test_konum_ucuz():
    assert konumlama_etiketi(7.0, 10.0) == "Ucuz"


def test_konum_pahali():
    assert konumlama_etiketi(13.0, 10.0) == "Pahalı"


def test_konum_notr_ve_sinirlar():
    assert konumlama_etiketi(10.5, 10.0) == "Nötr"
    assert konumlama_etiketi(8.0, 10.0) == "Ucuz"  # tam %80 sınırı
    assert konumlama_etiketi(12.0, 10.0) == "Pahalı"  # tam %120 sınırı
    assert konumlama_etiketi(8.1, 10.0) == "Nötr"


def test_konum_negatif_ve_eksik():
    assert konumlama_etiketi(-4.0, 10.0) == "Negatif"
    assert konumlama_etiketi(0.0, 10.0) == "Negatif"
    assert konumlama_etiketi(5.0, -3.0) == "—"
    assert konumlama_etiketi(None, 10.0) == "—"
    assert konumlama_etiketi(5.0, float("nan")) == "—"


def test_konum_yuksek_iyi_metrikler():
    assert konumlama_etiketi(0.30, 0.20, yuksek_iyi=True) == "Güçlü"
    assert konumlama_etiketi(0.10, 0.20, yuksek_iyi=True) == "Zayıf"
    assert konumlama_etiketi(0.21, 0.20, yuksek_iyi=True) == "Nötr"


def test_konum_ozel_esik():
    assert konumlama_etiketi(9.0, 10.0, esik=0.05) == "Ucuz"
    assert konumlama_etiketi(9.0, 10.0, esik=0.20) == "Nötr"


# ---------------------------------------------------------------- radar_verileri
def test_radar_normalizasyon():
    h, m = radar_verileri({"trailingPE": 5.0, "returnOnEquity": 0.3}, {"trailingPE": 10.0, "returnOnEquity": 0.2},
                          ["trailingPE", "returnOnEquity"])
    assert h["trailingPE"] == pytest.approx(0.5)
    assert h["returnOnEquity"] == pytest.approx(1.5)
    assert list(m) == [1.0, 1.0]


def test_radar_eksik_negatif_ve_kirpma():
    h, m = radar_verileri(
        {"trailingPE": -3.0, "priceToBook": 50.0, "returnOnEquity": None},
        {"trailingPE": 10.0, "priceToBook": 1.0, "returnOnEquity": 0.2},
        ["trailingPE", "priceToBook", "returnOnEquity"],
    )
    assert h["trailingPE"] == 0.0
    assert h["priceToBook"] == 3.0
    assert math.isnan(h["returnOnEquity"]) and math.isnan(m["returnOnEquity"])


# ---------------------------------------------------------------- karsilastirma_ozeti
def test_ozet_turkce_format():
    metin = karsilastirma_ozeti(
        {"trailingPE": 7.2, "priceToBook": 1.8, "returnOnEquity": 0.184},
        {"trailingPE": 10.4, "priceToBook": 2.1, "returnOnEquity": 0.142},
        kod="THYAO",
    )
    assert metin.startswith("THYAO hissesinde")
    assert "F/K 7,2" in metin and "(10,4)" in metin and "%31 altında" in metin
    assert "PD/DD 1,8" in metin and "altında" in metin
    assert "ROE %18,4" in metin and "(%14,2)" in metin and "4,2 puan üzerinde" in metin
    assert metin.endswith(".") and metin.count(";") == 2
    assert "\n" not in metin


def test_ozet_veri_yok_ve_negatif():
    assert "yeterli veri yok" in karsilastirma_ozeti({"trailingPE": 5.0}, {"trailingPE": None})
    assert "negatif" in metrik_aciklamasi("trailingPE", -2.0, 10.0)
    assert "(—)" in metrik_aciklamasi("priceToBook", None, 2.0)


# ---------------------------------------------------------------- sektör adı eşleme
def test_sektor_adi_tr_esleme():
    assert sektor_adi_tr("Financial Services") == "Finansal Hizmetler"
    assert sektor_adi_tr("Technology") == "Teknoloji"
    assert sektor_adi_tr("Consumer Staples") == "Temel Tüketim"
    assert sektor_adi_tr("health care") == "Sağlık"
    assert sektor_adi_tr(None) == "—"
    assert sektor_adi_tr("") == "—"
    assert sektor_adi_tr("Bilinmeyen Sektör") == "Bilinmeyen Sektör"


def test_sektor_normalize_turkce_girdi_ve_kapsam():
    assert sektor_normalize("Finansal Hizmetler") == "Financial Services"
    for s in ["Technology", "Industrials", "Consumer Defensive", "Financial Services", "Energy", "Basic Materials",
              "Real Estate", "Healthcare", "Communication Services", "Utilities"]:
        assert s in SEKTOR_TR


# ---------------------------------------------------------------- demo adaptör
def test_demo_adapter_deterministik():
    a, b = DemoSektorAdapter(), DemoSektorAdapter()
    assert a.demo is True
    assert a.sektor_haritasi() == b.sektor_haritasi()
    s1 = sektor_metrikleri("Financial Services", adapter=a)
    s2 = sektor_metrikleri("Financial Services", adapter=b)
    assert s1 == s2
    assert all(len(k) <= 10 for k in a.sektor_haritasi().values())


def test_demo_degerler_gercekci_araliklar():
    a = DemoSektorAdapter()
    banka = sektor_metrikleri("Financial Services", adapter=a)["trailingPE"]["medyan"]
    teknoloji = sektor_metrikleri("Technology", adapter=a)["trailingPE"]["medyan"]
    assert 3 <= banka <= 9
    assert 18 <= teknoloji <= 32
    assert set(a.sektor_haritasi()).issubset(set(DEMO_SEKTORLER))


def test_demo_paket_ve_tuple_arayuzu(monkeypatch):
    monkeypatch.setenv("BIST_DEMO", "1")
    sektor, medyan, hikmet, kaynak, uyari = hisse_sektor_karsilastir("AKBNK")
    assert sektor == "Finansal Hizmetler"
    assert kaynak == "Demo" and uyari is None
    assert set(medyan) == {"trailingPE", "priceToBook", "returnOnEquity"}
    assert all(isinstance(v, str) and "sektör medyan" in v for v in hikmet.values())
    p = sektor_karsilastirma_paketi("AKBNK")
    assert p["demo"] is True and len(p["kodlar"]) >= 3


# ---------------------------------------------------------------- canlı adaptör (sahte yfinance)
def test_canli_adapter_gruplama_cache_ve_hata(monkeypatch):
    sahte = {
        "A1": {"sector": "Financial Services", "trailingPE": 5.0, "priceToBook": 1.0, "returnOnEquity": 0.30},
        "A2": {"sector": "Financial Services", "trailingPE": 7.0, "priceToBook": 1.4, "returnOnEquity": 0.20},
        "A3": {"sector": "Financial Services", "trailingPE": None, "priceToBook": 1.2, "returnOnEquity": 0.25},
        "A4": {"sector": "Financial Services", "trailingPE": 6.0, "priceToBook": 1.1, "returnOnEquity": None},
        "B1": {"sector": "Energy", "trailingPE": 12.0},
    }
    cagri = []

    def getter(kod):
        cagri.append(kod)
        if kod == "HATA":
            raise RuntimeError("ağ hatası")
        return sahte.get(kod, {})

    ad = SektorEvrenAdapter(kodlar=list(sahte) + ["HATA"], info_getter=getter, max_kod=3)
    harita = ad.sektor_haritasi()
    assert harita["Financial Services"] == ["A1", "A2", "A3"]  # sektör başına max_kod
    assert harita["Energy"] == ["B1"]
    n = len(cagri)
    ad.sektor_haritasi()
    assert len(cagri) == n  # TTL önbelleği
    st = sektor_metrikleri("Financial Services", adapter=ad)
    assert st["priceToBook"]["medyan"] == pytest.approx(1.2)
    assert st["trailingPE"]["n"] == 2 and st["trailingPE"]["medyan"] is None  # yetersiz veri -> uydurma yok
    assert ad.hata_sayisi == 1


def test_canli_sektor_yoksa_uyari():
    ad = SektorEvrenAdapter(kodlar=["X"], info_getter=lambda k: {})
    sektor, medyan, hikmet, kaynak, uyari = hisse_sektor_karsilastir("X", adapter=ad)
    assert sektor == "—" and kaynak == "yfinance"
    assert "sektör bilgisi" in uyari


def test_istatistik_hesapla_none_atlar():
    st = istatistik_hesapla([1.0, None, 3.0, float("nan"), 2.0])
    assert st == {"medyan": 2.0, "ortalama": 2.0, "min": 1.0, "max": 3.0, "n": 3}


# ---------------------------------------------------------------- grafikler
def test_sektor_grafikleri():
    fig = sektor_barchart(7.2, 10.4, 5.0, 15.0, "F/K", "THYAO")
    assert len(fig.data) == 3
    bos = sektor_barchart(7.2, None, None, None, "F/K", "THYAO")
    assert len(bos.data) == 0
    h, m = radar_verileri({"trailingPE": 5.0}, {"trailingPE": 10.0}, ["trailingPE"])
    radar = sektor_radar(h, m, ["F/K"], "THYAO", "Sanayi")
    assert radar.data[0].type == "scatterpolar" and len(radar.data) == 2
