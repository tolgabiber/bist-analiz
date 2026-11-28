import hashlib
from datetime import datetime, timedelta

CATEGORIES = [
    "Finansal Rapor",
    "Sermaye Artırımı",
    "Kâr Dağıtımı",
    "Yönetim",
    "Sözleşme/Sipariş",
    "Pay Geri Alımı",
    "Diğer",
]

TEMPLATES = {
    "Finansal Rapor": "{kod} {donem} finansal sonuçlarını açıkladı. Özet: satış gelirleri ve FAVÖK beklentilere paralel.",
    "Sermaye Artırımı": "{kod} yönetim kurulu bedelsiz/bedelli sermaye artırımı sürecine ilişkin karar aldı.",
    "Kâr Dağıtımı": "{kod} genel kurul onayına sunulmak üzere temettü teklifini duyurdu.",
    "Yönetim": "{kod} yönetim kadrosunda değişiklik duyurusu yaptı.",
    "Sözleşme/Sipariş": "{kod} yeni sözleşme/sipariş bildirimi yayımladı.",
    "Pay Geri Alımı": "{kod} pay geri alım programı kapsamında işlem bildirdi.",
    "Diğer": "{kod} özel durum açıklaması yayımladı.",
}


def _seed(symbol: str) -> int:
    return int(hashlib.md5(symbol.encode("utf-8")).hexdigest()[:8], 16)


def demo_notifications(symbol: str, limit: int = 10) -> list[dict]:
    seed = _seed(symbol)
    start = datetime(2026, 1, 15, 10, 0)
    out = []
    for i in range(limit):
        cat = CATEGORIES[(seed + i) % len(CATEGORIES)]
        dt = start - timedelta(days=i * ((seed % 3) + 1), hours=(i * 2) % 7)
        donem = ["2026/9", "2026/6", "2026/3", "2025/12"][(seed + i) % 4]
        baslik = f"{symbol} - {cat} Bildirimi"
        ozet = TEMPLATES[cat].format(kod=symbol, donem=donem)
        out.append(
            {
                "tarih": dt.strftime("%Y-%m-%d %H:%M"),
                "baslik": baslik,
                "ozet": ozet,
                "kategori": cat,
                "url": f"https://www.kap.org.tr/tr/Bildirim/{seed % 900000 + i + 100000}",
                "demo": True,
            }
        )
    return out
