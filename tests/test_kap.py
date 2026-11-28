import io

import pandas as pd

from data.kap import CsvAdapter, DemoAdapter, kategori_siniflandir


def test_kategori_siniflandir_finansal():
    assert kategori_siniflandir("2026/9 finansal rapor açıklandı") == "Finansal Rapor"


def test_kategori_siniflandir_sermaye():
    assert kategori_siniflandir("Bedelsiz sermaye artırımı kararı") == "Sermaye Artırımı"


def test_kategori_siniflandir_diger():
    assert kategori_siniflandir("Özel durum açıklaması") == "Diğer"


def test_csv_adapter_esnek_basliklar():
    csv = "Date,Title,Summary,Category\n2026-01-01,Kar dağıtım teklifi,Detay,Kâr Dağıtımı\n"
    f = io.BytesIO(csv.encode("utf-8"))
    rows, source, warn = CsvAdapter().bildirimleri_getir("THYAO", limit=10, csv_file=f)
    assert source == "csv"
    assert warn is None
    assert len(rows) == 1
    assert rows[0]["kategori"] in {"Kâr Dağıtımı", "Diğer"}


def test_csv_adapter_required_columns_missing():
    csv = "foo,bar\na,b\n"
    f = io.BytesIO(csv.encode("utf-8"))
    rows, source, warn = CsvAdapter().bildirimleri_getir("THYAO", limit=10, csv_file=f)
    assert rows is None
    assert source == "csv"
    assert "tarih" in warn.lower() or "başlık" in warn.lower() or "baslık" in warn.lower()


def test_demo_adapter_deterministic():
    r1, s1, _ = DemoAdapter().bildirimleri_getir("THYAO", limit=5)
    r2, s2, _ = DemoAdapter().bildirimleri_getir("THYAO", limit=5)
    assert s1 == "demo" and s2 == "demo"
    assert r1 == r2
    assert all(x["demo"] for x in r1)


def test_demo_adapter_category_variety():
    rows, _, _ = DemoAdapter().bildirimleri_getir("ASELS", limit=10)
    cats = set(r["kategori"] for r in rows)
    assert len(cats) >= 3
