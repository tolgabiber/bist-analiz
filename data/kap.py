import io
import os
import re
from dataclasses import dataclass

import pandas as pd
import requests
from bs4 import BeautifulSoup

from data.kap_demo import demo_notifications

KAP_CACHE: dict[tuple[str, int], tuple[float, tuple[list[dict] | None, str, str | None]]] = {}
KAP_TTL_SECONDS = 1800


CATEGORY_KEYWORDS = {
    "Finansal Rapor": ["finansal rapor", "mali tablo", "bilanço", "gelir tablosu", "faaliyet raporu"],
    "Sermaye Artırımı": ["sermaye artır", "bedelli", "bedelsiz", "tavan artırım", "esas sözleşme"],
    "Kâr Dağıtımı": ["kar dağıt", "kâr dağıt", "temettü", "dividend", "pay başına"],
    "Yönetim": ["yönetim kurulu", "genel müdür", "atama", "istifa", "görevden ayrıl", "komite"],
    "Sözleşme/Sipariş": ["sözleşme", "sipariş", "ihale", "anlaşma", "protokol", "iş birliği"],
    "Pay Geri Alımı": ["geri alım", "pay geri", "hisse geri", "buyback"],
}


@dataclass
class KapNotification:
    tarih: str
    baslik: str
    ozet: str
    kategori: str
    url: str | None = None
    demo: bool = False

    def to_dict(self):
        return {
            "tarih": self.tarih,
            "baslik": self.baslik,
            "ozet": self.ozet,
            "kategori": self.kategori,
            "url": self.url,
            "demo": self.demo,
        }


def kategori_siniflandir(baslik: str) -> str:
    text = (baslik or "").lower()
    for cat, keywords in CATEGORY_KEYWORDS.items():
        if any(k in text for k in keywords):
            return cat
    return "Diğer"


def _now_epoch() -> float:
    import time

    return time.time()


def _cache_get(key: tuple[str, int]):
    now = _now_epoch()
    if key in KAP_CACHE:
        ts, val = KAP_CACHE[key]
        if now - ts <= KAP_TTL_SECONDS:
            return val
    return None


def _cache_set(key: tuple[str, int], value):
    KAP_CACHE[key] = (_now_epoch(), value)


def _normalise_rows(rows: list[dict], demo=False) -> list[dict]:
    out = []
    for row in rows:
        baslik = str(row.get("baslik") or "").strip()
        if not baslik:
            continue
        kategori = row.get("kategori") or kategori_siniflandir(baslik)
        out.append(
            KapNotification(
                tarih=str(row.get("tarih") or "—"),
                baslik=baslik,
                ozet=str(row.get("ozet") or ""),
                kategori=kategori,
                url=row.get("url"),
                demo=bool(row.get("demo", demo)),
            ).to_dict()
        )
    return out


class KapWebAdapter:
    USER_AGENT = "BISTAnalizV3/1.0 (+https://example.local; contact: support@example.local)"

    def bildirimleri_getir(self, kod: str, limit: int = 10):
        key = (kod, limit)
        cached = _cache_get(key)
        if cached is not None:
            return cached

        headers = {"User-Agent": self.USER_AGENT, "Accept": "text/html,application/json"}
        endpoints = [
            f"https://www.kap.org.tr/tr/sirket-bilgileri/ozet/{kod}",
            f"https://www.kap.org.tr/tr/BildirimAra?symbol={kod}",
        ]

        try:
            notifications = []
            for url in endpoints:
                resp = requests.get(url, headers=headers, timeout=6)
                if resp.status_code != 200:
                    continue
                parsed = self._parse_html(resp.text, limit=limit)
                if parsed:
                    notifications.extend(parsed)
                    break

            if not notifications:
                result = (None, "erişilemiyor", "KAP kaynağına şu an ulaşılamıyor. CSV içe aktarma veya demo veriyi kullanabilirsiniz.")
                _cache_set(key, result)
                return result

            norm = _normalise_rows(notifications[:limit], demo=False)
            result = (norm, "kap-web", None)
            _cache_set(key, result)
            return result

        except Exception:
            result = (None, "erişilemiyor", "KAP kaynağına şu an ulaşılamıyor. Lütfen daha sonra tekrar deneyin.")
            _cache_set(key, result)
            return result

    def _parse_html(self, html: str, limit: int = 10) -> list[dict]:
        soup = BeautifulSoup(html, "html.parser")
        candidates = []

        for item in soup.select("a, tr, li, div"):
            text = " ".join(item.get_text(" ", strip=True).split())
            if len(text) < 20:
                continue
            if not any(k in text.lower() for k in ["bildirim", "özel durum", "finansal", "kar", "kâr", "sermaye", "geri al"]):
                continue
            date = self._extract_date(text)
            href = item.get("href") if hasattr(item, "get") else None
            if href and href.startswith("/"):
                href = "https://www.kap.org.tr" + href
            candidates.append({"tarih": date or "—", "baslik": text[:140], "ozet": text[:220], "url": href})
            if len(candidates) >= limit:
                break

        if candidates:
            return candidates

        # fallback regex (test edilebilirlik ve dayanıklılık)
        lines = re.findall(r"([0-9]{2}\.[0-9]{2}\.[0-9]{4}[^\n]{10,180})", html)
        parsed = []
        for ln in lines[:limit]:
            parsed.append({"tarih": self._extract_date(ln) or "—", "baslik": ln[:140], "ozet": ln[:220], "url": None})
        return parsed

    @staticmethod
    def _extract_date(text: str) -> str | None:
        m = re.search(r"(\d{2}[./-]\d{2}[./-]\d{4}(?:\s+\d{2}:\d{2})?)", text)
        return m.group(1) if m else None


class CsvAdapter:
    COL_MAP = {
        "tarih": ["tarih", "date", "datetime", "zaman", "time"],
        "baslik": ["baslik", "başlık", "title", "konu", "subject"],
        "ozet": ["ozet", "özet", "summary", "aciklama", "açıklama", "description"],
        "kategori": ["kategori", "category", "tip", "type", "sinif", "sınıf"],
        "url": ["url", "link", "bağlantı", "baglanti"],
    }

    def bildirimleri_getir(self, kod: str, limit: int = 10, csv_file=None):
        if csv_file is None:
            return None, "csv", "CSV dosyası yüklenmedi."
        try:
            raw = csv_file.read()
            if isinstance(raw, str):
                content = raw
            else:
                content = raw.decode("utf-8-sig", errors="replace")
            df = pd.read_csv(io.StringIO(content))
            mapper = self._build_column_mapper(df.columns)
            if not mapper.get("tarih") or not mapper.get("baslik"):
                return None, "csv", "CSV içinde en az tarih ve başlık sütunları bulunmalı."

            rows = []
            for _, r in df.head(limit).iterrows():
                baslik = str(r.get(mapper["baslik"], "")).strip()
                if not baslik:
                    continue
                row = {
                    "tarih": str(r.get(mapper.get("tarih"), "—")),
                    "baslik": baslik,
                    "ozet": str(r.get(mapper.get("ozet"), "")),
                    "kategori": str(r.get(mapper.get("kategori"), "")).strip() if mapper.get("kategori") else "",
                    "url": str(r.get(mapper.get("url"), "")).strip() if mapper.get("url") else None,
                    "demo": False,
                }
                rows.append(row)

            return _normalise_rows(rows), "csv", None
        except Exception:
            return None, "csv", "CSV dosyası okunamadı. Dosya biçimini kontrol edin."

    def _build_column_mapper(self, columns):
        lowered = {str(c).strip().lower(): c for c in columns}
        out = {}
        for target, aliases in self.COL_MAP.items():
            for a in aliases:
                if a in lowered:
                    out[target] = lowered[a]
                    break
        return out


class DemoAdapter:
    def bildirimleri_getir(self, kod: str, limit: int = 10):
        rows = demo_notifications(kod, limit=limit)
        return _normalise_rows(rows, demo=True), "demo", "Demo modunda örnek KAP bildirimleri gösteriliyor."


def bildirimleri_getir(kod: str, limit: int = 10, csv_file=None):
    kod = (kod or "").strip().upper()
    if os.environ.get("BIST_DEMO") == "1":
        return DemoAdapter().bildirimleri_getir(kod, limit)

    if csv_file is not None:
        lst, source, warn = CsvAdapter().bildirimleri_getir(kod, limit, csv_file=csv_file)
        if lst:
            return lst, source, warn

    lst, source, warn = KapWebAdapter().bildirimleri_getir(kod, limit)
    if lst is None:
        return lst, source, warn
    return lst, source, warn
