# BIST Analiz Kartı v5

BIST Analiz Kartı v5, v4'teki tüm özellikleri (7 sekme, KAP paneli, alarmlar, Bilanço Trendi) korur ve ek olarak
**🏭 Sektör Karşılaştırması** getirir: hissenin F/K, PD/DD ve ROE değerlerinin sektör medyanına göre konumu.

## Sektör Karşılaştırması (v5)

### Nerede görünür?
- **📊 Analiz Kartı** → "Önemli Veriler" kutusunun altında **🏭 Sektör Karşılaştırması** kutusu:
  sektör adı (Türkçe), örneklemdeki hisse sayısı, F/K · PD/DD · ROE tablosu
  (Metrik | Hisse | Sektör Medyanı | Konum), 3 mini yatay bar grafiği (gri = sektör min–max aralığı,
  kırmızı çizgi = medyan, mavi kare = hisse) ve tek paragraf Türkçe özet.
- **📈 Bilanço Trendi** → özet şeridin altında radar grafiği (F/K, PD/DD, ROE, Net Marj, ROA; hisse/medyan oranı,
  medyan = 1x) ve metrik bazlı konum kartı + açıklama paragrafı.

### Nasıl çalışır?
1. `data/sector.py` → `SektorEvrenAdapter`, `data/bist_evren.py`'deki tüm kodlar için yfinance `info["sector"]`
   bilgisini **peş peşe** (paralel değil) çeker; her çağrı 5 sn zaman aşımı ve hata yakalama ile korunur.
2. Kodlar sektöre göre gruplanır; **sektör başına en fazla 10 kod** (evren listesindeki ilk 10) tutulur.
3. `sektor_metrikleri(sektor)` eş hisselerin `trailingPE`, `priceToBook`, `returnOnEquity` (+ `profitMargins`,
   `returnOnAssets`) değerlerini toplar, boş olanları atlar ve pandas ile medyan/ortalama/min/max hesaplar.
   İncelenen hissenin kendisi eş grup hesabına **dahil edilmez**. En az 3 geçerli değer yoksa medyan "—" olur.
4. Sektör evreni ve hisse bilgileri **1 saat (TTL=3600)** önbelleğe alınır. Canlı modda ilk hesaplama arka planda
   bir iş parçacığında yapılır; bu sırada ilerleme çubuğu ve "Sektör verileri hesaplanıyor..." göstergesi çıkar.
5. `analysis/sector_compare.py` konumlamayı yapar (%20 eşik):
   - F/K, PD/DD: hisse/medyan ≤ 0,80 → **Ucuz**, ≥ 1,20 → **Pahalı**, arası → **Nötr**
   - ROE, Net Marj, ROA: ≥ 1,20 → **Güçlü**, ≤ 0,80 → **Zayıf**, arası → **Nötr**
   - Hisse değeri negatif/sıfır (ör. zarar eden şirketin F/K'sı) → **Negatif**; veri yoksa → **—**

Programatik arayüz: `hisse_sektor_karsilastir(kod) -> (sektor, medyan_dict, hikmet_dict, kaynak_etiketi, uyari)`.

### Desteklenen sektörler (yfinance → Türkçe)
| yfinance | Türkçe |
|---|---|
| Financial Services | Finansal Hizmetler |
| Technology | Teknoloji |
| Industrials | Sanayi |
| Consumer Defensive | Temel Tüketim |
| Consumer Cyclical | Dayanıklı Tüketim |
| Energy | Enerji |
| Basic Materials | Temel Malzemeler |
| Real Estate | Gayrimenkul |
| Healthcare | Sağlık |
| Communication Services | İletişim Hizmetleri |
| Utilities | Elektrik ve Altyapı Hizmetleri |

Varyantlar (ör. "Consumer Staples", "Health Care", "Financial") aynı sektöre eşlenir; tanınmayan sektör adları olduğu gibi gösterilir.

### Veri kaynağı
Yalnızca **yfinance** (ücretsiz). Hisse değerleri yfinance özet (`info`) alanlarından, yani son 12 aylık
(trailing) verilerden gelir; bu nedenle Bilanço Trendi'ndeki yıl sonu oranlarından farklı olabilir.
Hiçbir medyan uydurulmaz: hesaplanamayan değerler "—" olarak gösterilir.

### Sınırlamalar
- yfinance'in BIST sektör sınıflandırması kaba ve bazen eksiktir; holdingler vb. beklenmedik sektörlerde görünebilir.
- Örneklem sektör başına en fazla 10 hisse ve yalnızca uygulamadaki BIST30/BIST100 evreniyle sınırlıdır; küçük
  örneklemde medyan oynak olabilir. Bankacılık gibi sektörlerde F/K ve PD/DD'nin anlamı diğer sektörlerden farklıdır.
- İlk canlı hesaplama ~80 kod için peş peşe istek gerektirir ve birkaç dakika sürebilir; Yahoo istek sınırına
  (rate limit) takılırsa sektör "—" görünür ve uyarı çıkar — uygulama çalışmaya devam eder.

### Demo modu
`BIST_DEMO=1` iken `DemoSektorAdapter` devreye girer: sabit bir sektör sınıflandırması ve her sektör için sabit
tohumlu (md5), gerçekçi aralıklarda (ör. bankacılık F/K ≈ 5-8, enerji ≈ 10-15, teknoloji ≈ 20-30) **sentetik**
değerler üretir. Arayüzde **DEMO VERİ** rozeti gösterilir. Demo değerleri gerçek piyasa verisi değildir.

> ⚠️ **Ucuz / Pahalı / Güçlü / Zayıf etiketleri yalnızca istatistiksel bir konumlamadır; yatırım tavsiyesi değildir.**

## v4 ile gelen yenilikler

- Yeni sekme: `📈 Bilanço Trendi`
  - 5 yıla kadar bilanço trendi (yfinance yıllık verisi kadar)
  - Grafikler: F/K & PD/DD, ROE & ROA, Net/FAVÖK marjı, endekslenmiş büyüme, Borç/Özkaynak & SNA
  - Üst özet şerit: ROE, Net Marj, F/K, PD/DD, Borç/Özkaynak, Sağlık Skoru
  - Yıllık metrik tablosu + CSV/JSON indirme
- Yeni veri katmanı: `data/fundamentals.py`
  - `finansallari_getir(kod)` ortak arayüzü
  - yfinance annual financials/balance_sheet/cashflow + yıl sonu fiyat eşleme
  - 24 saat TTL cache, hata toleransı
- Demo katmanı: `data/fundamentals_demo.py`
  - `BIST_DEMO=1` modunda deterministik sentetik 5 yıllık finansal veri
  - Arayüzde belirgin **DEMO VERİ** etiketi
- Yeni oran/puanlama katmanı: `analysis/ratios.py`
  - finansal oran fonksiyonları, CAGR/trend, özet tablo
  - 0-100 **Sağlık Skoru** (yalnızca bilanço kalitesi göstergesi)

## Bilanço Trendi sekmesi ne gösteriyor?

Sekme, seçili hisse için yıllık finansal tablo kalemlerini derleyip trend sunar:

- Gelir, Net Kâr, FAVÖK, Özkaynak
- ROE, ROA, Net Marj, FAVÖK Marjı
- Borç/Özkaynak, Cari Oran
- F/K ve PD/DD (yıl sonu fiyat + EPS/BVPS ile)

### Veri kaynağı ve 4-5 yıl sınırı

Kaynak önceliği:
1. Canlı modda **yfinance yıllık verisi**
2. Demo modda sentetik demo veri

Not: yfinance çoğu hissede yıllık veri olarak 4 civarı yıl döndürür. Uygulama bu durumda uyarı verir:

> "yfinance yıllık veri olarak N yıl sağlıyor; 5. yıl için resmî kaynak (KAP/MKK) gerekir."

### Sağlık Skoru nasıl hesaplanır?

Skor, aşağıdaki bileşenlerin ağırlıklı birleşimidir:

- ROE (%25)
- Net Marj (%20)
- Borç/Özkaynak (%20)
- FAVÖK Marjı (%20)
- Gelir büyümesi/CAGR (%15)

Skor 0-100 aralığında normalize edilir. Bu skor **yatırım tavsiyesi değildir**; yalnızca bilanço kalitesi için teknik bir karşılaştırma göstergesidir.

## v3 özellikleri (korunur)

- `📢 KAP Bildirimleri` paneli (Analiz Kartı içinde)
- `🔔 Alarmlar` sekmesi (Telegram/E-posta + SQLite)
- `alerts_runner.py` CLI (`--dry-run`, `--list`, `--loop`)

## Kurulum

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Ortam değişkenleri

`.env.example` dosyasını `.env` olarak kopyalayın:

```bash
cp .env.example .env
```

### Telegram
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

### SMTP
- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USER`
- `SMTP_PASSWORD`
- `SMTP_FROM`
- `SMTP_TO`
- `SMTP_TLS` (`starttls` / `ssl` / `plain`)

## Çalıştırma

Canlı veri:

```bash
streamlit run app.py
```

Demo (çevrimdışı) mod:

```bash
BIST_DEMO=1 streamlit run app.py
```

## Alarm Runner

```bash
python alerts_runner.py
python alerts_runner.py --list
BIST_DEMO=1 python alerts_runner.py --dry-run
python alerts_runner.py --loop --interval 900
```

## Testler

```bash
BIST_DEMO=1 pytest -q
```

## Docker

```bash
docker build -t bist-analiz-v5 .
docker run --rm -p 8501:8501 bist-analiz-v5
```

## Kapsam dışı

- Lisans gerektiren kapalı KAP API entegrasyonu
- Otomatik yatırım kararı/işlem otomasyonu

## Yasal Uyarı

**YATIRIM TAVSİYESİ DEĞİLDİR.** Uygulama eğitim/analiz amaçlıdır; nihai karar yatırımcı sorumluluğundadır.
