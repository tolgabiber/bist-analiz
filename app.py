"""
BIST Hisse Analiz Kartı
Hisse kodunu yazın (ör. BRYAT), uygulama fiyat verisini çeker,
göstergeleri hesaplar ve tek sayfalık teknik analiz kartını gösterir.
"""
import os
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(page_title="BIST Analiz Kartı", page_icon="📈", layout="wide")

# ---------------------------------------------------------------- yardımcılar
TR_HARF = str.maketrans("İIıŞşĞğÜüÖöÇç", "IIISSGGUUOOCC")


def tr(x, d=2):
    """Sayıyı Türkçe biçimde yazar: 1707.5 -> 1.707,50"""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def kisalt(x):
    """Büyük sayıları kısaltır: 48518 -> 48,5 B / 48,01 Milyar"""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    for bolen, ek in ((1e9, " Milyar"), (1e6, " Milyon"), (1e3, " Bin")):
        if abs(x) >= bolen:
            return tr(x / bolen, 2) + ek
    return tr(x, 0)


def fiyat(x):
    return tr(x, 2) + " TL"


# ---------------------------------------------------------------- veri
def demo_veri():
    """İnternet olmadan test için yapay veri (BIST_DEMO=1 ile açılır)."""
    rng = np.random.default_rng(7)
    n = 500
    idx = pd.bdate_range(end=pd.Timestamp.today(), periods=n)
    yol = np.concatenate([np.linspace(0, 0.35, 250), np.linspace(0.35, -0.25, 250)])
    kapanis = 2000 * np.exp(yol + np.cumsum(rng.normal(0, 0.012, n)) * 0.6)
    acilis = kapanis * (1 + rng.normal(0, 0.006, n))
    yuksek = np.maximum(acilis, kapanis) * (1 + abs(rng.normal(0, 0.008, n)))
    dusuk = np.minimum(acilis, kapanis) * (1 - abs(rng.normal(0, 0.008, n)))
    df = pd.DataFrame({"Open": acilis, "High": yuksek, "Low": dusuk, "Close": kapanis,
                       "Volume": rng.integers(30_000, 250_000, n).astype(float),
                       "Dividends": 0.0}, index=idx)
    df.iloc[-120, df.columns.get_loc("Dividends")] = 40.0
    endeks = pd.Series(10000 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=idx)
    bilgi = {"longName": "Demo Holding A.Ş.", "sector": "Yatırım Hizmetleri",
             "marketCap": 48.0e9, "trailingPE": 11.2, "priceToBook": 1.16}
    return df, bilgi, endeks


@st.cache_data(ttl=900, show_spinner=False)
def veri_cek(kod):
    if os.environ.get("BIST_DEMO") == "1":
        return demo_veri()
    import yfinance as yf
    t = yf.Ticker(kod + ".IS")
    df = t.history(period="2y", auto_adjust=False)
    if df is None or df.empty:
        return None, None, None
    df = df.dropna(subset=["Close"])
    try:
        bilgi = t.info or {}
    except Exception:
        bilgi = {}
    try:
        endeks = yf.Ticker("XU100.IS").history(period="1y")["Close"]
    except Exception:
        endeks = None
    return df, bilgi, endeks


# ---------------------------------------------------------------- hesaplar
def rsi(seri, n=14):
    fark = seri.diff()
    kazanc = fark.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    kayip = (-fark.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = kazanc / kayip.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def seviyeler(df, fiyat_simdi):
    """Grafikte fiyatın sık döndüğü noktaları bulup destek/direnç seviyelerine çevirir."""
    son = df.tail(500)
    w = 5
    h, l = son["High"].values, son["Low"].values
    noktalar = []
    for i in range(w, len(son) - w):
        if h[i] == h[i - w:i + w + 1].max():
            noktalar.append(h[i])
        if l[i] == l[i - w:i + w + 1].min():
            noktalar.append(l[i])
    noktalar += [son["High"].tail(252).max(), son["Low"].tail(252).min()]
    noktalar.sort()

    # Birbirine %1,5'ten yakın noktaları tek seviyede birleştir
    kumeler = []
    for p in noktalar:
        if kumeler and abs(p - np.mean(kumeler[-1])) / p < 0.015:
            kumeler[-1].append(p)
        else:
            kumeler.append([p])
    lv = [float(np.mean(k)) for k in kumeler]

    def seyrelt(liste):
        cikti = []
        for p in liste:
            if all(abs(p - q) / q > 0.02 for q in cikti):
                cikti.append(p)
        return cikti

    destek = seyrelt(sorted([p for p in lv if p < fiyat_simdi * 0.995], reverse=True))[:4]
    direnc = seyrelt(sorted([p for p in lv if p > fiyat_simdi * 1.005]))[:6]

    # Yeterli seviye yoksa yüzde adımlarla tamamla
    carpan = 0.95
    while len(destek) < 4:
        aday = (destek[-1] if destek else fiyat_simdi) * carpan
        destek.append(aday)
    while len(direnc) < 6:
        aday = (direnc[-1] if direnc else fiyat_simdi) * 1.05
        direnc.append(aday)
    return destek, direnc


def analiz(df, bilgi, endeks):
    c = df["Close"]
    son = float(c.iloc[-1])
    onceki = float(c.iloc[-2])
    ma50 = c.rolling(50).mean()
    ma200 = c.rolling(200).mean()
    r = rsi(c)
    yil = df.tail(252)

    # Beta: hissenin endekse göre oynaklığı
    beta = bilgi.get("beta")
    if endeks is not None and len(endeks) > 60:
        e = endeks.copy()
        e.index = e.index.tz_localize(None) if e.index.tz is not None else e.index
        cc = c.copy()
        cc.index = cc.index.tz_localize(None) if cc.index.tz is not None else cc.index
        g = pd.concat([cc.pct_change(), e.pct_change()], axis=1, join="inner").dropna().tail(252)
        if len(g) > 60 and g.iloc[:, 1].var() > 0:
            beta = g.iloc[:, 0].cov(g.iloc[:, 1]) / g.iloc[:, 1].var()

    # Temettü verimi: son 1 yılda dağıtılan kâr payı / fiyat
    temettu = None
    if "Dividends" in df:
        top = df["Dividends"].tail(252).sum()
        temettu = top / son * 100 if top > 0 else 0.0

    destek, direnc = seviyeler(df, son)
    m50, m200 = float(ma50.iloc[-1]), float(ma200.iloc[-1])
    egim = float(ma50.iloc[-1] / ma50.iloc[-20] - 1) if not np.isnan(ma50.iloc[-20]) else 0

    if son < m200 and m50 < m200 and egim < 0:
        trend, yon = "düşüş trendi devam ediyor", -1
    elif son > m200 and m50 > m200 and egim > 0:
        trend, yon = "yükseliş trendi devam ediyor", 1
    else:
        trend, yon = "yatay / kararsız bir seyir izliyor", 0

    return dict(
        son=son, degisim=son - onceki, degisim_yuzde=(son / onceki - 1) * 100,
        ma50=m50, ma200=m200, rsi=float(r.iloc[-1]), rsi_seri=r, ma50_s=ma50, ma200_s=ma200,
        hacim=float(df["Volume"].iloc[-1]), ort_hacim=float(df["Volume"].tail(63).mean()),
        gun_dusuk=float(df["Low"].iloc[-1]), gun_yuksek=float(df["High"].iloc[-1]),
        y52_dusuk=float(yil["Low"].min()), y52_yuksek=float(yil["High"].max()),
        getiri_1y=(son / float(yil["Close"].iloc[0]) - 1) * 100,
        beta=beta, temettu=temettu, destek=destek, direnc=direnc, trend=trend, yon=yon,
        fk=bilgi.get("trailingPE"), pddd=bilgi.get("priceToBook"),
        piyasa=bilgi.get("marketCap"), sektor=bilgi.get("sector") or "—",
        ad=bilgi.get("longName") or bilgi.get("shortName") or "",
    )


def rsi_yorum(v):
    if v >= 70:
        return "aşırı alım bölgesinde, kâr satışı riski artar"
    if v <= 30:
        return "aşırı satım bölgesinde, tepki alımı gelebilir"
    return "nötr bölgede, yön için hacim önemli"


# ---------------------------------------------------------------- görünüm
CSS = """
<style>
.block-container{padding-top:1.2rem;max-width:1250px}
.kutu{border:2px solid var(--renk);border-radius:8px;padding:10px 14px;margin-bottom:12px;background:#fff}
.kutu h4{color:var(--renk);text-align:center;margin:0 0 8px;font-size:1.02rem;text-decoration:underline}
.kutu table{width:100%;border-collapse:collapse;font-size:.88rem}
.kutu td{padding:3px 4px;color:#1a1a1a;vertical-align:top}
.kutu td.k{font-weight:700;color:var(--renk);width:34px}
.kutu ul{margin:0;padding-left:18px;font-size:.88rem;color:#1a1a1a}
.kutu li{margin-bottom:3px}
.baslik{font-size:2.4rem;font-weight:800;line-height:1;margin:0;color:#111}
.alt{font-weight:600;margin:4px 0 8px;color:#333}
.fiyat{font-size:1.7rem;font-weight:800;color:#111}
.uyari{border-top:2px solid #e0a800;padding-top:8px;font-size:.82rem;color:#333}
@media (prefers-color-scheme: dark){.kutu{background:#fff}}
</style>
"""


def kutu(baslik, renk, icerik):
    return f'<div class="kutu" style="--renk:{renk}"><h4>{baslik}</h4>{icerik}</div>'


def tablo(satirlar, anahtar_sutun=False):
    html = "<table>"
    for s in satirlar:
        if anahtar_sutun:
            html += f'<tr><td class="k">{s[0]}</td><td>{s[1]}</td><td>{s[2]}</td></tr>'
        else:
            html += f"<tr><td>{s[0]}</td><td style='text-align:right;font-weight:600'>{s[1]}</td></tr>"
    return html + "</table>"


def liste(maddeler, isaret=""):
    return "<ul>" + "".join(f"<li>{isaret}{m}</li>" for m in maddeler) + "</ul>"


def grafik(df, a):
    son = df.tail(252)
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.62, 0.19, 0.19],
                        vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=son.index, open=son["Open"], high=son["High"], low=son["Low"],
                                 close=son["Close"], name="Fiyat",
                                 increasing_line_color="#16a34a", decreasing_line_color="#dc2626"),
                  row=1, col=1)
    fig.add_trace(go.Scatter(x=son.index, y=a["ma50_s"].tail(252), name="MA 50",
                             line=dict(color="#2563eb", width=1.6)), row=1, col=1)
    fig.add_trace(go.Scatter(x=son.index, y=a["ma200_s"].tail(252), name="MA 200",
                             line=dict(color="#dc2626", width=1.6)), row=1, col=1)
    for i, p in enumerate(a["direnc"][:4]):
        fig.add_hline(y=p, line=dict(color="#dc2626", dash="dot", width=1), row=1, col=1,
                      annotation_text=f"R{i+1} {tr(p)}", annotation_font_color="#dc2626",
                      annotation_font_size=10)
    for i, p in enumerate(a["destek"][:3]):
        fig.add_hline(y=p, line=dict(color="#16a34a", dash="dot", width=1), row=1, col=1,
                      annotation_text=f"D{i+1} {tr(p)}", annotation_font_color="#16a34a",
                      annotation_font_size=10, annotation_position="bottom right")
    renk = np.where(son["Close"] >= son["Open"], "#16a34a", "#dc2626")
    fig.add_trace(go.Bar(x=son.index, y=son["Volume"], marker_color=renk, name="Hacim"), row=2, col=1)
    fig.add_trace(go.Scatter(x=son.index, y=a["rsi_seri"].tail(252), name="RSI 14",
                             line=dict(color="#7c3aed", width=1.4)), row=3, col=1)
    for y in (30, 70):
        fig.add_hline(y=y, line=dict(color="#999", dash="dash", width=1), row=3, col=1)
    fig.update_layout(height=640, margin=dict(l=8, r=8, t=10, b=8), showlegend=False,
                      xaxis_rangeslider_visible=False, dragmode=False,
                      plot_bgcolor="#fff", paper_bgcolor="#fff", font=dict(color="#222"))
    fig.update_yaxes(title_text="TL", row=1, col=1, gridcolor="#eee")
    fig.update_yaxes(title_text="Hacim", row=2, col=1, gridcolor="#eee")
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=3, col=1, gridcolor="#eee")
    fig.update_xaxes(gridcolor="#eee")
    return fig


# ---------------------------------------------------------------- sayfa
st.markdown(CSS, unsafe_allow_html=True)

varsayilan = st.query_params.get("h", "")
with st.form("ara"):
    c1, c2 = st.columns([3, 1])
    girdi = c1.text_input("Hisse kodu", value=varsayilan, placeholder="Örnek: BRYAT, THYAO, ASELS",
                          label_visibility="collapsed")
    tik = c2.form_submit_button("Analiz et", width="stretch")

kod = girdi.strip().upper().translate(TR_HARF).replace(".IS", "")
if not kod:
    st.info("Analiz kartını görmek için bir BIST hisse kodu yazın ve **Analiz et**'e basın.")
    st.stop()

st.query_params["h"] = kod
with st.spinner(f"{kod} verileri alınıyor..."):
    try:
        df, bilgi, endeks = veri_cek(kod)
    except Exception as hata:
        st.error(f"Veri alınamadı: {hata}. Birkaç dakika sonra tekrar deneyin.")
        st.stop()

if df is None or len(df) < 210:
    st.error(f"'{kod}' için yeterli fiyat verisi bulunamadı. Kodu kontrol edin "
             "(en az 10 aylık işlem geçmişi gerekir).")
    st.stop()

a = analiz(df, bilgi, endeks)
D, R = a["destek"], a["direnc"]
renk_deg = "#dc2626" if a["degisim"] < 0 else "#16a34a"

# --- Üst: kimlik + teknik analiz özeti + dirençler
sol, orta, sag = st.columns([1.05, 2.2, 1.1])
with sol:
    st.markdown(
        f'<p class="baslik">{kod} 🇹🇷</p><p class="alt">{a["ad"]}</p>'
        f'<span class="fiyat">{tr(a["son"])} TL</span> '
        f'<span style="color:{renk_deg};font-weight:700">{tr(a["degisim"])} '
        f'({tr(a["degisim_yuzde"])}%)</span>', unsafe_allow_html=True)
    st.markdown(kutu("Piyasa Bilgileri", "#1e40af", tablo([
        ("Piyasa Değeri", kisalt(a["piyasa"]) + " TL" if a["piyasa"] else "—"),
        ("Sektör", a["sektor"]),
        ("Hacim", kisalt(a["hacim"])),
        ("Ort. Hacim (3 Ay)", kisalt(a["ort_hacim"])),
        ("Gün Aralığı", f'{tr(a["gun_dusuk"])} - {tr(a["gun_yuksek"])}'),
        ("52H Aralığı", f'{tr(a["y52_dusuk"])} - {tr(a["y52_yuksek"])}'),
        ("Son Kapanış", tr(a["son"])),
    ])), unsafe_allow_html=True)
    getiri_renk = "#dc2626" if a["getiri_1y"] < 0 else "#16a34a"
    st.markdown(kutu("Önemli Veriler", "#1e40af", tablo([
        ("F/K Oranı", tr(a["fk"], 1) + "x" if a["fk"] else "—"),
        ("Fiyat / Defter", tr(a["pddd"], 3) if a["pddd"] else "—"),
        ("Temettü Verimi", "%" + tr(a["temettu"], 1) if a["temettu"] is not None else "—"),
        ("Beta", tr(a["beta"], 2) if a["beta"] is not None else "—"),
        ("1 Yıllık Getiri", f'<span style="color:{getiri_renk}">{"-" if a["getiri_1y"] < 0 else ""}%{tr(abs(a["getiri_1y"]), 1)}</span>'),
        ("RSI (14)", tr(a["rsi"], 2)),
    ])), unsafe_allow_html=True)

with orta:
    ozet = [
        f"{kod}'ta {a['trend']}.",
        f"{tr(D[0])} TL bölgesi kritik destek olarak izlenmeli.",
        f"{tr(R[1])} TL üzeri kapanışlar kısa vadeli pozitif sinyal olur.",
        f"{tr(D[1])} TL altı kapanışlar düşüşü derinleştirebilir.",
    ]
    st.markdown(kutu("Teknik Analiz", "#1e40af", liste(ozet, "✅ ")), unsafe_allow_html=True)
    st.markdown(f"**MA 50 (mavi):** {tr(a['ma50'])} &nbsp;&nbsp; "
                f"<span style='color:#dc2626'>**MA 200 (kırmızı):** {tr(a['ma200'])}</span>",
                unsafe_allow_html=True)
    st.plotly_chart(grafik(df, a), width="stretch",
                    config={"displayModeBar": False, "scrollZoom": False})

with sag:
    etiket_r = ["İlk Direnç", "Kısa Vadeli Direnç", "Orta Direnç", "Güçlü Direnç", "Ana Direnç", "Hedef Bölge"]
    st.markdown(kutu("Dirençler", "#dc2626", tablo(
        [(f"R{i+1}", fiyat(p), etiket_r[i]) for i, p in enumerate(R)], True)), unsafe_allow_html=True)
    etiket_d = ["Destek Bölgesi", "Kritik Destek", "Ana Destek", "Güçlü Destek"]
    st.markdown(kutu("Destekler", "#16a34a", tablo(
        [(f"D{i+1}", fiyat(p), etiket_d[i]) for i, p in enumerate(D)], True)), unsafe_allow_html=True)
    st.markdown(kutu("Kilit Seviyeler 🔑", "#1e40af", liste([
        f"{tr(D[0])} TL bölgesi kritik destek.",
        f"{tr(R[1])} TL üzeri kapanış pozitif görünümü güçlendirir.",
        f"{tr(R[2])} TL aşılırsa {tr(R[3])} TL hedefe gidebilir.",
        f"{tr(D[1])} TL altı kapanışlar düşüşü derinleştirebilir.",
        f"RSI {tr(a['rsi'])}: {rsi_yorum(a['rsi'])}.",
    ])), unsafe_allow_html=True)

# --- Alt: senaryolar ve notlar
yorum = {
    -1: "Uzun vadeli düşüş trendi devam ediyor.",
    1: "Uzun vadeli yükseliş trendi devam ediyor.",
    0: "Fiyat belirgin bir yön bulamadı, seviyeler önemli.",
}[a["yon"]]
k1, k2, k3, k4, k5 = st.columns(5)
k1.markdown(kutu("Teknik Yorum", "#1e40af", liste([
    yorum, f"{tr(D[0])} TL bölgesi kritik destek konumunda.",
    f"{tr(R[1])} TL üzeri kapanışlar tepkiyi güçlendirir.",
    f"{tr(D[1])} TL altı kapanışlar satışları hızlandırır."])), unsafe_allow_html=True)
k2.markdown(kutu("Pozitif Senaryo", "#16a34a", liste([
    f"{tr(R[1])} TL üzeri kapanış.", f"{tr(R[2])} TL seviyesinin aşılması.",
    f"{tr(R[3])} TL hedefi.", f"{tr(R[4])} - {tr(R[5])} TL bandına hareket.",
    "Hacim artışı ile trend dönüşü."], "☑️ ")), unsafe_allow_html=True)
k3.markdown(kutu("Negatif Senaryo", "#dc2626", liste([
    f"{tr(D[1])} TL altı kapanış.", f"{tr(D[2])} TL desteğinin kırılması.",
    f"{tr(D[3])} TL bölgesine geri çekilme.", "Satışların hızlanması.",
    "RSI'ın 35 altına sarkması."], "❌ ")), unsafe_allow_html=True)
k4.markdown(kutu("Takip Listem", "#1e40af", liste([
    f"{tr(R[0])} ilk direnç", f"{tr(R[1])} kısa vadeli direnç", f"{tr(R[2])} orta direnç",
    f"{tr(D[0])} destek", f"{tr(D[1])} kritik destek",
    f"Hacim (>{kisalt(a['ort_hacim'] * 1.5)}) kontrolü", "RSI 50 seviyesi takip",
    f"Stop seviyesi: {tr(D[1])} altı"], "▫️ ")), unsafe_allow_html=True)
k5.markdown(kutu("Notlarım ✏️", "#ea580c", liste([
    "Piyasa genelindeki risk iştahı yakından izlenmeli.",
    "Hacimli günler daha güçlü hareket getirir.",
    "Haber akışı ve bilanço dönemleri oynaklığı artırır.",
    "Kısa vadede spekülatif hareketlere açık.",
    "Yatırım tavsiyesi değildir."])), unsafe_allow_html=True)

st.markdown('<div class="uyari">⚠️ <b>YATIRIM TAVSİYESİ DEĞİLDİR.</b> Bu kart, geçmiş fiyat '
            'verisinden otomatik hesaplanan teknik göstergeleri içerir. Veriler yaklaşık 15 dakika '
            'gecikmelidir. Kararlarınızı kendi risk profilinize göre alınız.</div>',
            unsafe_allow_html=True)
