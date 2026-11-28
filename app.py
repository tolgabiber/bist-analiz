import json
import os
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from alerts.engine import ALARM_TYPES, kontrol_et
from alerts.notify import kanal_durumu
from alerts.notify import eposta_gonder, telegram_gonder
from alerts.store import AlarmStore
from analysis.backtest import ma_cross_backtest
from analysis.indicators import moving_average, risk_metrics, rsi
from analysis.levels import fibonacci_retracement_levels, pivot_points_classic, support_resistance_levels
from analysis.ratios import saglik_skoru, trend_yonu, yillik_buyume, ozet_tablo
from analysis.sector_compare import (
    METRIK_TANIM,
    OZET_METRIKLERI,
    RADAR_METRIKLERI,
    deger_metni,
    etiket_rengi,
    karsilastirma_ozeti,
    radar_verileri,
)
from data.bist_evren import UNIVERSES
from data.fetcher import fetch_many, fetch_symbol, is_demo_mode
from data.fundamentals import finansallari_getir
from data.kap import bildirimleri_getir
from data.sector import get_adapter, sektor_adi_tr, sektor_karsilastirma_paketi
from ui.charts import (
    borc_grafigi,
    buyume_grafigi,
    equity_curve_chart,
    fk_pddd_grafigi,
    marj_grafigi,
    normalized_compare_chart,
    price_chart,
    roe_grafigi,
    sektor_barchart,
    sektor_radar,
)
from ui.components import box, bullet, inject_css, legal_warning, table
from utils.formatting import fiyat, kisalt, normalize_symbol, ratio_to_percent, tr

load_dotenv()
st.set_page_config(page_title="BIST Analiz Kartı v5", page_icon="📈", layout="wide")
inject_css()


@st.cache_data(ttl=900, show_spinner=False)
def analyze_symbol(symbol: str, period: str = "2y", ttl: int = 900):
    result = fetch_symbol(symbol, period=period, ttl=ttl)
    if result.df is None or len(result.df) < 210:
        return result, None

    df = result.df
    c = df["Close"]
    ma50_s = moving_average(c, 50)
    ma200_s = moving_average(c, 200)
    rsi_s = rsi(c)

    last = float(c.iloc[-1])
    prev = float(c.iloc[-2])
    year = df.tail(252)
    supports, resistances = support_resistance_levels(df, last)

    rm = risk_metrics(df, result.benchmark)
    info = result.info or {}

    div_yield = None
    if "Dividends" in df:
        div_sum = df["Dividends"].tail(252).sum()
        div_yield = float(div_sum / last * 100) if div_sum > 0 else 0.0

    m50, m200 = float(ma50_s.iloc[-1]), float(ma200_s.iloc[-1])
    slope = float(ma50_s.iloc[-1] / ma50_s.iloc[-20] - 1) if not np.isnan(ma50_s.iloc[-20]) else 0

    if last < m200 and m50 < m200 and slope < 0:
        trend, direction = "düşüş trendi devam ediyor", -1
    elif last > m200 and m50 > m200 and slope > 0:
        trend, direction = "yükseliş trendi devam ediyor", 1
    else:
        trend, direction = "yatay / kararsız bir seyir izliyor", 0

    analysis = {
        "son": last,
        "degisim": last - prev,
        "degisim_yuzde": (last / prev - 1) * 100,
        "ma50": m50,
        "ma200": m200,
        "ma50_s": ma50_s,
        "ma200_s": ma200_s,
        "rsi": float(rsi_s.iloc[-1]),
        "rsi_seri": rsi_s,
        "hacim": float(df["Volume"].iloc[-1]),
        "ort_hacim": float(df["Volume"].tail(63).mean()),
        "gun_dusuk": float(df["Low"].iloc[-1]),
        "gun_yuksek": float(df["High"].iloc[-1]),
        "y52_dusuk": float(year["Low"].min()),
        "y52_yuksek": float(year["High"].max()),
        "getiri_1y": (last / float(year["Close"].iloc[0]) - 1) * 100,
        "destek": supports,
        "direnc": resistances,
        "trend": trend,
        "yon": direction,
        "fk": info.get("trailingPE"),
        "pddd": info.get("priceToBook"),
        "piyasa": info.get("marketCap"),
        "sektor": info.get("sector") or "—",
        "ad": info.get("longName") or info.get("shortName") or "",
        "temettu": div_yield,
        "fd_favok": info.get("enterpriseToEbitda"),
        "roe": info.get("returnOnEquity"),
        "net_kar_marji": info.get("profitMargins"),
        "borc_ozkaynak": info.get("debtToEquity"),
        "serbest_nakit": info.get("freeCashflow"),
        "risk": rm,
        "pivot": pivot_points_classic(df),
        "fibonacci": fibonacci_retracement_levels(df),
    }
    return result, analysis


def get_period_df(df: pd.DataFrame, period_label: str) -> pd.DataFrame:
    if period_label == "3A":
        return df.tail(63)
    if period_label == "6A":
        return df.tail(126)
    if period_label == "1Y":
        return df.tail(252)
    return df.tail(504)


def render_downloads(symbol: str, analysis: dict, fig):
    flat = {
        "kod": symbol,
        "son_fiyat": analysis["son"],
        "degisim_yuzde": analysis["degisim_yuzde"],
        "rsi": analysis["rsi"],
        "ma50": analysis["ma50"],
        "ma200": analysis["ma200"],
        "volatilite": analysis["risk"]["volatilite"],
        "max_drawdown": analysis["risk"]["max_drawdown"],
        "sharpe": analysis["risk"]["sharpe"],
        "atr14": analysis["risk"]["atr14"],
        "beta": analysis["risk"]["beta"],
    }
    c1, c2, c3 = st.columns(3)
    c1.download_button("JSON indir", data=json.dumps(flat, ensure_ascii=False, indent=2), file_name=f"{symbol}_analiz.json", mime="application/json", use_container_width=True)
    c2.download_button("CSV indir", data=pd.DataFrame([flat]).to_csv(index=False).encode("utf-8-sig"), file_name=f"{symbol}_analiz.csv", mime="text/csv", use_container_width=True)

    png_data = None
    try:
        png_data = fig.to_image(format="png", width=1400, height=900, scale=2)
    except Exception:
        png_data = None

    c3.download_button("Grafiği PNG indir", data=png_data if png_data else b"", file_name=f"{symbol}_grafik.png", mime="image/png", disabled=png_data is None, use_container_width=True)


def rsi_yorum(v):
    if v >= 70:
        return "aşırı alım bölgesinde, kâr satışı riski artar"
    if v <= 30:
        return "aşırı satım bölgesinde, tepki alımı gelebilir"
    return "nötr bölgede, yön için hacim önemli"


def _delta(curr, prev, as_percent=False):
    if curr is None or prev is None or curr != curr or prev != prev:
        return "—"
    diff = curr - prev
    if as_percent:
        return f"{tr(diff, 1)} puan"
    return tr(diff, 2)


def _trend_line(df: pd.DataFrame, col: str, title: str, as_percent=False):
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    if len(s) < 2:
        return f"{title} için yeterli yıl verisi yok."
    s3 = s.tail(min(3, len(s)))
    start = s3.iloc[0] * (100 if as_percent else 1)
    end = s3.iloc[-1] * (100 if as_percent else 1)
    yo = trend_yonu(s3)
    suffix = "%" if as_percent else ""
    return f"{title} son {len(s3)} yılda {tr(start, 1)}{suffix} → {tr(end, 1)}{suffix} {yo}."


def _display_value(v, d=2, percent=False):
    if v is None or v != v:
        return "—"
    if percent:
        return f"%{tr(v * 100, d)}"
    return tr(v, d)


def sektor_paketi_getir(symbol: str) -> dict:
    """Sektör paketini spinner ile getirir; canlı modda evren arka planda hesaplanır."""
    with st.spinner("Sektör verileri hesaplanıyor..."):
        try:
            return sektor_karsilastirma_paketi(symbol, bekle=False)
        except Exception:
            return {"kod": symbol, "sektor": None, "sektor_tr": "—", "kodlar": [], "istatistik": {}, "medyan": {},
                    "hisse": {}, "hikmet": {}, "kaynak": "—", "demo": False, "hazir": True,
                    "uyari": "Sektör verileri alınırken beklenmeyen bir hata oluştu (—)."}


def _sektor_bekleme_gostergesi(paket: dict, yer: str):
    adapter = get_adapter()
    st.progress(float(getattr(adapter, "ilerleme", 0.0)), text="Sektör evreni hesaplanıyor...")
    st.caption(paket["uyari"])
    st.button("🔄 Sektör verisini yenile", key=f"sektor_yenile_{yer}")


def _etiket_html(etiket: str) -> str:
    return f'<span style="color:{etiket_rengi(etiket)};font-weight:700">{etiket}</span>'


def render_sektor_kutusu(symbol: str):
    """📊 Analiz Kartı: 🏭 Sektör Karşılaştırması kutusu."""
    paket = sektor_paketi_getir(symbol)
    rozet = ' <span style="background:#dc2626;color:#fff;border-radius:6px;padding:1px 6px;font-size:.72rem">DEMO VERİ</span>' if paket.get("demo") else ""
    if not paket.get("hazir", True):
        st.markdown(box("🏭 Sektör Karşılaştırması", "#7c3aed", f"<p>Sektör: <b>{paket['sektor_tr']}</b></p>"), unsafe_allow_html=True)
        _sektor_bekleme_gostergesi(paket, "kart")
        return

    n_kod = len(paket.get("kodlar") or [])
    ust = (f"<p style='margin:0 0 6px;font-size:.86rem'>Sektör: <b>{paket['sektor_tr']}</b>{rozet}<br>"
           f"Sektördeki hisse sayısı (örneklem): <b>{n_kod if paket.get('sektor') else '—'}</b></p>")
    satirlar = "<tr><td><b>Metrik</b></td><td><b>Hisse</b></td><td><b>Medyan</b></td><td><b>Konum</b></td></tr>"
    for m in OZET_METRIKLERI:
        hik = paket.get("hikmet", {}).get(m, {"etiket": "—"})
        satirlar += (f"<tr><td>{METRIK_TANIM[m]['ad']}</td><td>{deger_metni(m, paket.get('hisse', {}).get(m))}</td>"
                     f"<td>{deger_metni(m, paket.get('medyan', {}).get(m))}</td><td>{_etiket_html(hik['etiket'])}</td></tr>")
    ozet = karsilastirma_ozeti(paket.get("hisse", {}), paket.get("medyan", {}), kod=symbol, metrikler=OZET_METRIKLERI)
    icerik = ust + f"<table>{satirlar}</table><p style='margin:6px 0 0;font-size:.82rem'>{ozet}</p>"
    st.markdown(box("🏭 Sektör Karşılaştırması", "#7c3aed", icerik), unsafe_allow_html=True)

    if paket.get("uyari"):
        st.warning(paket["uyari"])
        return
    for m in OZET_METRIKLERI:
        ist = paket["istatistik"].get(m, {})
        fig = sektor_barchart(paket["hisse"].get(m), ist.get("medyan"), ist.get("min"), ist.get("max"),
                              METRIK_TANIM[m]["ad"], symbol, yuzde=METRIK_TANIM[m]["yuzde"])
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False}, key=f"sektor_bar_{m}")
    st.caption(f"Kaynak: {paket['kaynak']} · Medyanlar sektördeki en fazla 10 eş hisseden (hisse hariç) hesaplanır. "
               "Etiketler yatırım tavsiyesi değildir.")


def render_sektor_radar_bolumu(symbol: str):
    """📈 Bilanço Trendi: radar + sektör konum kartı."""
    st.markdown("##### 🏭 Sektör Karşılaştırması")
    paket = sektor_paketi_getir(symbol)
    if not paket.get("hazir", True):
        _sektor_bekleme_gostergesi(paket, "bilanco")
        return
    if paket.get("demo"):
        st.error("DEMO VERİ — sektör medyanları sentetiktir.")
    if paket.get("uyari"):
        st.warning(paket["uyari"])
        return
    h_s, m_s = radar_verileri(paket["hisse"], paket["medyan"], RADAR_METRIKLERI)
    adlar = [METRIK_TANIM[m]["ad"] for m in RADAR_METRIKLERI]
    r1, r2 = st.columns([1.3, 1])
    with r1:
        st.plotly_chart(sektor_radar(h_s, m_s, adlar, symbol, paket["sektor_tr"]), use_container_width=True, key="sektor_radar")
        st.caption("Radar, hisse değerinin sektör medyanına oranını gösterir (kırmızı halka = medyan = 1x). "
                   "F/K ve PD/DD'de 1x altı görece ucuz; ROE, net marj ve ROA'da 1x üstü görece güçlüdür.")
    with r2:
        satirlar = [(METRIK_TANIM[m]["ad"],
                     f"{deger_metni(m, paket['hisse'].get(m))} / {deger_metni(m, paket['medyan'].get(m))} · "
                     f"{_etiket_html(paket['hikmet'][m]['etiket'])}") for m in RADAR_METRIKLERI]
        ozet = karsilastirma_ozeti(paket["hisse"], paket["medyan"], kod=symbol, metrikler=RADAR_METRIKLERI)
        st.markdown(box(f"Sektör Konumu — {paket['sektor_tr']}", "#7c3aed",
                        "<p style='font-size:.8rem;margin:0 0 4px'>Hisse / Sektör medyanı · Konum</p>" + table(satirlar)
                        + f"<p style='margin:8px 0 0;font-size:.84rem'>{ozet}</p>"), unsafe_allow_html=True)
        st.caption(f"Kaynak: {paket['kaynak']} · örneklem: {len(paket.get('kodlar') or [])} hisse. Hisse değerleri yfinance "
                   "özet verisinden (son 12 ay) alınır; yıllık tablodaki değerlerden farklı olabilir. Yatırım tavsiyesi değildir.")


def render_bilanco_trendi_tab(symbol: str):
    st.markdown("#### 5 Yıllık Bilanço Trendi")
    df_fin, source, warning = finansallari_getir(symbol)

    source_map = {
        "yfinance": "yfinance",
        "demo": "Demo",
        "erişilemiyor": "Erişilemiyor",
    }

    st.caption(f"Kaynak: **{source_map.get(source, source)}**")
    if warning:
        st.warning(warning)

    if df_fin is None or df_fin.empty:
        st.info(
            "Bu hisse için yıllık bilanço verisi bulunamadı; KAP bildirimlerinden finansal raporları inceleyebilirsiniz "
            "(📊 Analiz Kartı > 📢 KAP Bildirimleri)."
        )
        legal_warning()
        return

    if df_fin.attrs.get("demo"):
        st.error("DEMO VERİ")

    df_fin = df_fin.sort_values("Yıl")
    score, _, score_desc = saglik_skoru(df_fin)

    last = df_fin.iloc[-1]
    prev = df_fin.iloc[-2] if len(df_fin) >= 2 else pd.Series(dtype=float)

    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("ROE", _display_value(last.get("ROE"), d=1, percent=True), _delta(last.get("ROE"), prev.get("ROE"), as_percent=True))
    m2.metric("Net Marj", _display_value(last.get("Net Marj"), d=1, percent=True), _delta(last.get("Net Marj"), prev.get("Net Marj"), as_percent=True))
    m3.metric("F/K", _display_value(last.get("F/K"), d=2), _delta(last.get("F/K"), prev.get("F/K")))
    m4.metric("PD/DD", _display_value(last.get("PD/DD"), d=2), _delta(last.get("PD/DD"), prev.get("PD/DD")))
    m5.metric("Borç/Özkaynak", _display_value(last.get("Borç/Özkaynak"), d=2), _delta(last.get("Borç/Özkaynak"), prev.get("Borç/Özkaynak")), delta_color="inverse")
    m6.metric("Sağlık Skoru", f"{score}/100", f"{score - (saglik_skoru(df_fin.iloc[:-1])[0] if len(df_fin) >= 2 else score)} puan")

    render_sektor_radar_bolumu(symbol)

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(fk_pddd_grafigi(df_fin), use_container_width=True)
        st.caption(_trend_line(df_fin, "F/K", "F/K"))
    with c2:
        st.plotly_chart(roe_grafigi(df_fin), use_container_width=True)
        st.caption(_trend_line(df_fin, "ROE", "ROE", as_percent=True))

    c3, c4 = st.columns(2)
    with c3:
        st.plotly_chart(marj_grafigi(df_fin), use_container_width=True)
        st.caption(_trend_line(df_fin, "Net Marj", "Net marj", as_percent=True))
    with c4:
        st.plotly_chart(buyume_grafigi(df_fin), use_container_width=True)
        growth = yillik_buyume(df_fin.get("Gelir", pd.Series(dtype=float))).get("cagr")
        if growth is None:
            st.caption("Gelir büyümesi için yeterli veri yok.")
        else:
            st.caption(f"Gelir CAGR yaklaşık %{tr(growth * 100, 1)} seviyesinde.")

    c5, c6 = st.columns(2)
    with c5:
        st.plotly_chart(borc_grafigi(df_fin), use_container_width=True)
        st.caption(_trend_line(df_fin, "Borç/Özkaynak", "Borç/Özkaynak"))
    with c6:
        st.markdown("##### Sağlık Skoru Açıklaması")
        st.info(score_desc)

    out_df = ozet_tablo(df_fin).reset_index()
    st.markdown("##### Yıllık Metrik Tablosu")
    st.dataframe(out_df, use_container_width=True, hide_index=True)

    st.download_button(
        "Yıllık tabloyu CSV indir",
        data=out_df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{symbol}_bilanco_trendi.csv",
        mime="text/csv",
    )
    st.download_button(
        "Özet JSON indir",
        data=json.dumps(out_df.to_dict(orient="records"), ensure_ascii=False, indent=2),
        file_name=f"{symbol}_bilanco_trendi.json",
        mime="application/json",
    )

    legal_warning()


def render_kap_panel(symbol: str):
    st.markdown("### 📢 KAP Bildirimleri")
    csv_file = st.file_uploader("KAP CSV yükle (opsiyonel)", type=["csv"], key="kap_csv")
    kap_rows, source, warning = bildirimleri_getir(symbol, limit=10, csv_file=csv_file)

    source_map = {
        "kap-web": "KAP Web",
        "csv": "CSV",
        "demo": "Demo",
        "erişilemiyor": "Erişilemiyor",
    }
    st.caption(f"Kaynak: **{source_map.get(source, source)}**")

    if warning:
        st.warning(warning)

    if not kap_rows:
        st.info("Bu hisse için gösterilecek KAP bildirimi bulunamadı.")
        return

    if any(r.get("demo") for r in kap_rows):
        st.error("DEMO VERİ")

    categories = sorted(set(x["kategori"] for x in kap_rows))
    c1, c2 = st.columns([1, 2])
    cat_filter = c1.selectbox("Kategori filtresi", options=["Tümü"] + categories)
    search = c2.text_input("Bildirimlerde ara", placeholder="başlık/özet içinde ara")

    view = []
    for r in kap_rows:
        if cat_filter != "Tümü" and r["kategori"] != cat_filter:
            continue
        text = f"{r.get('baslik', '')} {r.get('ozet', '')}".lower()
        if search and search.lower() not in text:
            continue
        view.append(r)

    if not view:
        st.info("Filtreye uygun bildirim bulunamadı.")
        return

    palette = {
        "Finansal Rapor": "#2563eb",
        "Sermaye Artırımı": "#7c3aed",
        "Kâr Dağıtımı": "#16a34a",
        "Yönetim": "#ea580c",
        "Sözleşme/Sipariş": "#0d9488",
        "Pay Geri Alımı": "#dc2626",
        "Diğer": "#64748b",
    }

    for row in view:
        color = palette.get(row["kategori"], "#64748b")
        title = row["baslik"]
        if row.get("url"):
            title = f"[{title}]({row['url']})"
        st.markdown(
            f"<div style='border-left:4px solid {color};padding:8px 10px;margin:6px 0;background:rgba(148,163,184,0.08)'>"
            f"<div style='font-size:.82rem;opacity:.85'>{row['tarih']} • <b>{row['kategori']}</b></div>"
            f"<div style='font-weight:700'>{title}</div>"
            f"<div style='font-size:.9rem'>{row.get('ozet','')}</div></div>",
            unsafe_allow_html=True,
        )

    st.download_button(
        "KAP bildirimlerini CSV indir",
        data=pd.DataFrame(view).to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{symbol}_kap_bildirimleri.csv",
        mime="text/csv",
    )


def env_status_line(label: str, ok: bool):
    if ok:
        st.success(f"{label}: ayarlı")
    else:
        st.warning(f"{label}: ayarlı değil")


def fetcher_for_alert(symbol: str):
    return fetch_symbol(symbol, ttl=120)


def run_alert_check_once(store: AlarmStore, dry_run: bool = False):
    return kontrol_et(store, fetcher_for_alert, cooldown_hours=6, dry_run=dry_run)


st.sidebar.markdown("### Ayarlar")
ttl = st.sidebar.slider("Önbellek TTL (sn)", min_value=60, max_value=3600, value=900, step=60)
st.sidebar.caption("KAP web erişimi + CSV fallback + demo adaptörü aktif.")
if is_demo_mode():
    st.sidebar.success("Demo mod aktif (BIST_DEMO=1)")

varsayilan = normalize_symbol(st.query_params.get("h", "THYAO")) or "THYAO"
with st.form("ara"):
    c1, c2 = st.columns([4, 1])
    code_in = c1.text_input("Hisse kodu", value=varsayilan, placeholder="Örnek: THYAO", label_visibility="collapsed")
    run_btn = c2.form_submit_button("Analiz et", use_container_width=True)

symbol = normalize_symbol(code_in)
if symbol:
    st.query_params["h"] = symbol

if "watchlist" not in st.session_state:
    st.session_state.watchlist = [symbol] if symbol else []
if "alarm_prefill" not in st.session_state:
    st.session_state.alarm_prefill = symbol

result, analysis = analyze_symbol(symbol or "THYAO", ttl=ttl)

if result.message:
    st.warning(result.message)
if result.df is None or analysis is None:
    if result.error_type == "no_data":
        st.error("Veri yok: Hisse kodu bulunamadı veya yeterli geçmiş veri yok.")
    elif result.error_type == "invalid_symbol":
        st.error("Kod hatalı: Lütfen BIST hisse kodunu kontrol edin.")
    elif result.error_type in {"network_timeout", "network_error"}:
        st.error("Ağ hatası: Veri sağlayıcıya erişilemedi. Sonra tekrar deneyin.")
    else:
        st.error("Beklenmeyen bir hata oluştu.")
    legal_warning()
    st.stop()

store = AlarmStore()


tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["📊 Analiz Kartı", "⚖️ Karşılaştırma", "🔍 Tarayıcı", "⭐ İzleme Listesi", "🧰 Araçlar", "🔔 Alarmlar", "📈 Bilanço Trendi"])

with tab1:
    period = st.radio("Zaman aralığı", options=["3A", "6A", "1Y", "2Y"], horizontal=True, index=2)
    chart_type = st.radio("Grafik tipi", ["Mum", "Çizgi", "Alan"], horizontal=True)

    df_view = get_period_df(result.df, period)
    analysis_local = analysis.copy()
    analysis_local["rsi_seri"] = rsi(result.df["Close"])
    fig = price_chart(df_view, analysis_local, chart_type=chart_type)

    D, R = analysis["destek"], analysis["direnc"]
    renk_deg = "#dc2626" if analysis["degisim"] < 0 else "#16a34a"

    sol, orta, sag = st.columns([1.05, 2.2, 1.1])
    with sol:
        st.markdown(
            f'<p class="baslik">{symbol} 🇹🇷</p><p class="alt">{analysis["ad"]}</p>'
            f'<span class="fiyat">{tr(analysis["son"])} TL</span> '
            f'<span style="color:{renk_deg};font-weight:700">{tr(analysis["degisim"])} '
            f'({tr(analysis["degisim_yuzde"])}%)</span>',
            unsafe_allow_html=True,
        )
        st.markdown(box("Piyasa Bilgileri", "#1e40af", table([
            ("Piyasa Değeri", kisalt(analysis["piyasa"]) + " TL" if analysis["piyasa"] else "—"),
            ("Sektör", sektor_adi_tr(analysis["sektor"])),
            ("Hacim", kisalt(analysis["hacim"])),
            ("Ort. Hacim (3 Ay)", kisalt(analysis["ort_hacim"])),
            ("Gün Aralığı", f'{tr(analysis["gun_dusuk"])} - {tr(analysis["gun_yuksek"])}'),
            ("52H Aralığı", f'{tr(analysis["y52_dusuk"])} - {tr(analysis["y52_yuksek"])}'),
        ])), unsafe_allow_html=True)

        st.markdown(box("Önemli Veriler", "#1e40af", table([
            ("F/K Oranı", tr(analysis["fk"], 1) + "x" if analysis["fk"] else "—"),
            ("Fiyat / Defter", tr(analysis["pddd"], 3) if analysis["pddd"] else "—"),
            ("Temettü Verimi", "%" + tr(analysis["temettu"], 1) if analysis["temettu"] is not None else "—"),
            ("FD/FAVÖK", tr(analysis["fd_favok"], 2) if analysis["fd_favok"] is not None else "—"),
            ("ROE", ratio_to_percent(analysis["roe"] * 100 if analysis["roe"] is not None else None)),
            ("Net Kâr Marjı", ratio_to_percent(analysis["net_kar_marji"] * 100 if analysis["net_kar_marji"] is not None else None)),
            ("Borç/Özkaynak", tr(analysis["borc_ozkaynak"], 2) if analysis["borc_ozkaynak"] is not None else "—"),
            ("Serbest Nakit Akışı", kisalt(analysis["serbest_nakit"]) + " TL" if analysis["serbest_nakit"] is not None else "—"),
        ])), unsafe_allow_html=True)

        render_sektor_kutusu(symbol)

    with orta:
        ozet = [
            f"{symbol}'ta {analysis['trend']}.",
            f"{tr(D[0])} TL bölgesi kritik destek olarak izlenmeli.",
            f"{tr(R[1])} TL üzeri kapanışlar kısa vadeli pozitif sinyal olabilir.",
            f"{tr(D[1])} TL altı kapanışlar düşüşü derinleştirebilir.",
        ]
        st.markdown(box("Teknik Analiz", "#1e40af", bullet(ozet, "✅ ")), unsafe_allow_html=True)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "scrollZoom": False})
        render_downloads(symbol, analysis, fig)

    with sag:
        st.markdown(box("Dirençler", "#dc2626", table([(f"R{i+1}", fiyat(p), "") for i, p in enumerate(R)], True)), unsafe_allow_html=True)
        st.markdown(box("Destekler", "#16a34a", table([(f"D{i+1}", fiyat(p), "") for i, p in enumerate(D)], True)), unsafe_allow_html=True)
        risk = analysis["risk"]
        st.markdown(box("Risk Metrikleri", "#1e40af", table([
            ("Yıllık Volatilite", ratio_to_percent(risk["volatilite"])),
            ("Maks. Düşüş", ratio_to_percent(risk["max_drawdown"])),
            ("Sharpe", tr(risk["sharpe"], 2) if risk["sharpe"] == risk["sharpe"] else "—"),
            ("ATR(14)", tr(risk["atr14"], 2) if risk["atr14"] == risk["atr14"] else "—"),
            ("Beta", tr(risk["beta"], 2) if risk["beta"] == risk["beta"] else "—"),
        ])), unsafe_allow_html=True)

    p1, p2 = st.columns(2)
    with p1:
        piv = analysis["pivot"]
        st.subheader("Pivot Noktaları (Klasik)")
        st.dataframe(pd.DataFrame({"Seviye": list(piv.keys()), "Değer": [tr(v) for v in piv.values()]}), use_container_width=True, hide_index=True)
    with p2:
        fib = analysis["fibonacci"]
        st.subheader("Fibonacci Geri Çekilme")
        st.dataframe(pd.DataFrame({"Seviye": list(fib.keys()), "Değer": [tr(v) for v in fib.values()]}), use_container_width=True, hide_index=True)

    k1, k2, k3, k4, k5 = st.columns(5)
    yorum = {-1: "Uzun vadeli düşüş trendi devam ediyor.", 1: "Uzun vadeli yükseliş trendi devam ediyor.", 0: "Fiyat belirgin bir yön bulamadı, seviyeler önemli."}[analysis["yon"]]
    k1.markdown(box("Teknik Yorum", "#1e40af", bullet([yorum, f"RSI {tr(analysis['rsi'])}: {rsi_yorum(analysis['rsi'])}. "])), unsafe_allow_html=True)
    k2.markdown(box("Pozitif Senaryo", "#16a34a", bullet([f"{tr(R[1])} üzeri kapanış", f"{tr(R[2])} aşılırsa ivmelenme", f"{tr(R[3])} hedefi"], "☑️ ")), unsafe_allow_html=True)
    k3.markdown(box("Negatif Senaryo", "#dc2626", bullet([f"{tr(D[1])} altı kapanış", f"{tr(D[2])} kırılırsa satış", f"{tr(D[3])} bölgesine geri çekilme"], "❌ ")), unsafe_allow_html=True)
    k4.markdown(box("Takip Listem", "#1e40af", bullet([f"{tr(R[0])} ilk direnç", f"{tr(D[0])} ana destek", "Hacim/RSI eşiklerini takip et"], "▫️ ")), unsafe_allow_html=True)
    k5.markdown(box("Notlarım ✏️", "#ea580c", bullet(["Haber akışı oynaklığı artırabilir.", "Kendi risk planına sadık kal.", "Yatırım tavsiyesi değildir."])), unsafe_allow_html=True)

    st.markdown("---")
    render_kap_panel(symbol)
    legal_warning()

with tab2:
    st.markdown("#### 2-5 hisse ile karşılaştırma")
    raw = st.text_input("Kodlar (virgülle)", value=f"{symbol},ASELS,THYAO")
    symbols = [normalize_symbol(x) for x in raw.split(",") if normalize_symbol(x)]
    symbols = list(dict.fromkeys(symbols))[:5]

    if len(symbols) < 2:
        st.info("En az 2 hisse kodu girin.")
    else:
        with st.spinner("Karşılaştırma verileri alınıyor..."):
            data_map = fetch_many(symbols, ttl=ttl)

        price_map, rows = {}, []
        bench = None
        for s in symbols:
            r = data_map[s]
            if r.df is None or len(r.df) < 252:
                continue
            df = r.df
            close = df["Close"]
            price_map[s] = close.tail(252)
            if bench is None:
                bench = r.benchmark.tail(252) if r.benchmark is not None else None
            rs = rsi(close).iloc[-1]
            one_m, three_m, one_y = close.tail(21), close.tail(63), close.tail(252)
            pos52 = (close.iloc[-1] - one_y.min()) / (one_y.max() - one_y.min()) * 100 if one_y.max() > one_y.min() else np.nan
            info = r.info or {}
            rows.append({"Kod": s, "Son Fiyat": close.iloc[-1], "Günlük %": (close.iloc[-1] / close.iloc[-2] - 1) * 100, "1A %": (one_m.iloc[-1] / one_m.iloc[0] - 1) * 100, "3A %": (three_m.iloc[-1] / three_m.iloc[0] - 1) * 100, "1Y %": (one_y.iloc[-1] / one_y.iloc[0] - 1) * 100, "RSI": rs, "F/K": info.get("trailingPE"), "PD/DD": info.get("priceToBook"), "Piyasa Değeri": info.get("marketCap"), "52H Konumu %": pos52})

        if not price_map:
            st.warning("Karşılaştırma için yeterli veri bulunamadı.")
        else:
            st.plotly_chart(normalized_compare_chart(price_map, bench), use_container_width=True)
            df_sum = pd.DataFrame(rows)
            st.dataframe(df_sum, use_container_width=True, hide_index=True)
            st.download_button("Özet CSV indir", data=df_sum.to_csv(index=False).encode("utf-8-sig"), file_name="karsilastirma.csv", mime="text/csv")
    legal_warning()

with tab3:
    st.markdown("#### BIST Tarayıcı")
    c1, c2 = st.columns(2)
    universe_name = c1.selectbox("Evren", list(UNIVERSES.keys()))
    max_count = c2.slider("Maksimum hisse", min_value=15, max_value=len(UNIVERSES[universe_name]), value=min(40, len(UNIVERSES[universe_name])))

    f1, f2, f3 = st.columns(3)
    rsi_min, rsi_max = f1.slider("RSI aralığı", 0, 100, (35, 70))
    trend_sel = f2.selectbox("Fiyat / MA durumu", ["Fark etmez", "MA50 üstü", "MA200 üstü", "MA50 altı", "MA200 altı"])
    cross_days = f3.slider("Golden/Death cross son N gün", min_value=0, max_value=60, value=20)

    g1, g2, g3 = st.columns(3)
    vol_mult = g1.slider("Hacim > ortalama hacmin X katı", 0.5, 5.0, 1.2, 0.1)
    near_52h = g2.slider("52H zirvesine yakınlık (%)", 0, 30, 15)
    daily_min, daily_max = g3.slider("Günlük değişim aralığı (%)", -15.0, 15.0, (-4.0, 6.0), 0.1)

    if st.button("Tarayıcıyı Çalıştır", use_container_width=True):
        symbols = UNIVERSES[universe_name][:max_count]
        progress = st.progress(0.0, text="Başlatılıyor...")

        def progress_cb(val, txt):
            progress.progress(min(val, 1.0), text=txt)

        data = fetch_many(symbols, ttl=ttl, progress_callback=progress_cb)
        rows = []
        for s in symbols:
            r = data[s]
            try:
                if r.df is None or len(r.df) < 220:
                    continue
                df = r.df
                close = df["Close"]
                ma50, ma200 = moving_average(close, 50), moving_average(close, 200)
                rs = float(rsi(close).iloc[-1])
                daily = float((close.iloc[-1] / close.iloc[-2] - 1) * 100)
                vol_ok = float(df["Volume"].iloc[-1] / df["Volume"].tail(63).mean())
                y52h = float(df["High"].tail(252).max())
                dist52 = float((y52h - close.iloc[-1]) / y52h * 100)

                cross = "Yok"
                if cross_days > 0:
                    sig = (ma50 > ma200).astype(int)
                    changes = sig.diff().fillna(0).tail(cross_days)
                    if (changes == 1).any():
                        cross = "Golden"
                    elif (changes == -1).any():
                        cross = "Death"

                cond = rsi_min <= rs <= rsi_max
                if trend_sel == "MA50 üstü":
                    cond = cond and close.iloc[-1] > ma50.iloc[-1]
                elif trend_sel == "MA200 üstü":
                    cond = cond and close.iloc[-1] > ma200.iloc[-1]
                elif trend_sel == "MA50 altı":
                    cond = cond and close.iloc[-1] < ma50.iloc[-1]
                elif trend_sel == "MA200 altı":
                    cond = cond and close.iloc[-1] < ma200.iloc[-1]

                cond = cond and (vol_ok >= vol_mult) and (dist52 <= near_52h) and (daily_min <= daily <= daily_max)

                if cond:
                    rows.append({"Kod": s, "Son Fiyat": close.iloc[-1], "Günlük %": daily, "RSI": rs, "MA50": ma50.iloc[-1], "MA200": ma200.iloc[-1], "Hacim/Ort": vol_ok, "52H Uzaklık %": dist52, "Kesişim": cross})
            except Exception:
                continue

        progress.empty()
        if not rows:
            st.info("Filtrelere uyan hisse bulunamadı.")
        else:
            df_scan = pd.DataFrame(rows).sort_values(by=["RSI", "Hacim/Ort"], ascending=[True, False])
            st.dataframe(df_scan, use_container_width=True, hide_index=True)
            st.download_button("Tarama sonuçlarını CSV indir", data=df_scan.to_csv(index=False).encode("utf-8-sig"), file_name="tarayici_sonuclar.csv", mime="text/csv")
    legal_warning()

with tab4:
    st.markdown("#### İzleme Listesi")
    add_col, rem_col = st.columns([3, 1])
    new_sym = add_col.text_input("Hisse ekle", placeholder="Örn: EREGL")
    if rem_col.button("Ekle", use_container_width=True):
        ns = normalize_symbol(new_sym)
        if ns and ns not in st.session_state.watchlist:
            st.session_state.watchlist.append(ns)

    if st.session_state.watchlist:
        remove = st.multiselect("Listeden çıkar", st.session_state.watchlist)
        if st.button("Seçilenleri kaldır"):
            st.session_state.watchlist = [x for x in st.session_state.watchlist if x not in set(remove)]

    wl = st.session_state.watchlist
    if not wl:
        st.info("İzleme listesi boş.")
    else:
        with st.spinner("İzleme listesi verileri alınıyor..."):
            data = fetch_many(wl, ttl=ttl)
        rows = []
        for s in wl:
            r = data[s]
            if r.df is None or len(r.df) < 3:
                continue
            close = r.df["Close"]
            rows.append({"Kod": s, "Son Fiyat": close.iloc[-1], "Günlük %": (close.iloc[-1] / close.iloc[-2] - 1) * 100, "RSI": float(rsi(close).iloc[-1])})

        wdf = pd.DataFrame(rows)
        st.dataframe(wdf, use_container_width=True, hide_index=True)
        st.download_button("CSV indir", data=wdf.to_csv(index=False).encode("utf-8-sig"), file_name="izleme_listesi.csv", mime="text/csv")

        target_sym = st.selectbox("Bu hisseden alarm kur", options=wl)
        if st.button("Seçili hisseyi alarm formuna gönder"):
            st.session_state.alarm_prefill = target_sym
            st.success(f"{target_sym} alarm formuna aktarıldı (🔔 Alarmlar sekmesini açın).")

    up = st.file_uploader("CSV yükle (Kod sütunu olmalı)", type=["csv"])
    if up is not None:
        try:
            udf = pd.read_csv(up)
            if "Kod" in udf.columns:
                loaded = [normalize_symbol(str(x)) for x in udf["Kod"].dropna().tolist()]
                st.session_state.watchlist = list(dict.fromkeys([x for x in loaded if x]))
                st.success("İzleme listesi yüklendi.")
            else:
                st.error("CSV içinde 'Kod' sütunu bulunmalı.")
        except Exception:
            st.error("CSV okunamadı.")
    legal_warning()

with tab5:
    st.markdown("#### Pozisyon / Risk Hesaplayıcı")
    r1, r2, r3, r4, r5 = st.columns(5)
    capital = r1.number_input("Sermaye", value=100000.0, step=1000.0)
    risk_pct = r2.number_input("Risk %", value=1.0, step=0.1)
    entry = r3.number_input("Giriş", value=100.0, step=0.1)
    stop = r4.number_input("Stop", value=95.0, step=0.1)
    rr = r5.number_input("R/R hedefi", value=2.0, step=0.1)

    per_share_risk = max(entry - stop, 0.0001)
    risk_amount = capital * risk_pct / 100
    lot = int(risk_amount / per_share_risk)
    target = entry + per_share_risk * rr

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Risk Tutarı", fiyat(risk_amount))
    s2.metric("Lot", tr(lot, 0))
    s3.metric("Stop Mesafesi", fiyat(per_share_risk))
    s4.metric("Hedef Fiyat", fiyat(target))

    st.markdown("---")
    st.markdown("#### Basit Backtest (MA50/MA200)")
    b1, b2, b3 = st.columns(3)
    fast = b1.slider("Hızlı MA", 5, 100, 50)
    slow = b2.slider("Yavaş MA", 50, 300, 200)
    initial = b3.number_input("Başlangıç sermayesi", value=100.0, step=10.0)

    if slow <= fast:
        st.error("Yavaş MA, hızlı MA'dan büyük olmalıdır.")
    else:
        bt = ma_cross_backtest(result.df, fast=fast, slow=slow, initial_capital=initial)
        st.plotly_chart(equity_curve_chart(bt["data"]), use_container_width=True)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Strateji Toplam Getiri", ratio_to_percent(bt["strategy_total_return"]))
        m2.metric("Al-Tut Toplam Getiri", ratio_to_percent(bt["buy_hold_total_return"]))
        m3.metric("Maks. Düşüş", ratio_to_percent(bt["max_drawdown"]))
        m4.metric("İşlem Sayısı / Kazanma", f"{bt['trade_count']} / %{tr(bt['win_rate'], 1)}")

    legal_warning()

with tab6:
    st.markdown("#### Alarm Yönetimi")
    status = kanal_durumu()
    cst1, cst2 = st.columns(2)
    with cst1:
        env_status_line("Telegram", status["telegram"])
    with cst2:
        env_status_line("E-posta (SMTP)", status["email"])

    with st.form("alarm_ekle"):
        c1, c2, c3, c4 = st.columns(4)
        alarm_symbol = c1.text_input("Hisse", value=st.session_state.get("alarm_prefill", symbol), placeholder="Örn: THYAO")
        alarm_type = c2.selectbox("Alarm tipi", options=list(ALARM_TYPES.keys()), format_func=lambda x: ALARM_TYPES[x])
        operator = c3.selectbox("Operatör", options=[">", "<", ">=", "<=", "="])
        threshold = c4.number_input("Eşik", value=0.0, step=0.1)

        k1, k2, k3 = st.columns(3)
        channel = k1.selectbox("Kanal", options=["telegram", "email", "her_ikisi"], format_func=lambda x: {"telegram": "Telegram", "email": "E-posta", "her_ikisi": "Her ikisi"}[x])
        target = k2.text_input("Hedef (opsiyonel)", placeholder="E-posta alıcısı veya chat id")
        note = k3.text_input("Not", placeholder="Alarm açıklaması")

        add_alarm = st.form_submit_button("Alarm ekle", use_container_width=True)
        if add_alarm:
            ns = normalize_symbol(alarm_symbol)
            if not ns:
                st.error("Geçerli bir hisse kodu girin.")
            else:
                store.create_alarm(ns, alarm_type, operator, float(threshold), channel, hedef=target, note=note)
                st.success("Alarm kaydedildi.")

    st.markdown("---")
    st.subheader("Aktif Alarmlar")
    alarms = store.list_alarms(active_only=False)
    if not alarms:
        st.info("Henüz alarm yok.")
    else:
        for a in alarms:
            cols = st.columns([3, 2, 2, 2, 2, 1, 1, 1])
            cols[0].markdown(f"**#{a['id']} {a['kod']}**")
            cols[1].write(ALARM_TYPES.get(a["tip"], a["tip"]))
            cols[2].write(f"{a.get('operator') or ''} {a.get('esik')}")
            cols[3].write(a["kanal"])
            cols[4].write("Aktif" if a["aktif"] else "Pasif")

            if cols[5].button("A/P", key=f"toggle_{a['id']}"):
                store.toggle_alarm(a["id"], not bool(a["aktif"]))
                st.rerun()
            if cols[6].button("Sil", key=f"del_{a['id']}"):
                store.delete_alarm(a["id"])
                st.rerun()
            if cols[7].button("Eşik+", key=f"inc_{a['id']}"):
                try:
                    current = float(a.get("esik") or 0)
                except Exception:
                    current = 0.0
                store.update_alarm(a["id"], esik=current + 1)
                st.rerun()

    st.markdown("---")
    c_run, c_test = st.columns(2)
    if c_run.button("Şimdi kontrol et", use_container_width=True):
        tetiklenen = run_alert_check_once(store, dry_run=False)
        if not tetiklenen:
            st.info("Koşulları sağlayan aktif alarm yok.")
        else:
            st.success(f"{len(tetiklenen)} alarm koşulu sağlandı.")
            for t in tetiklenen:
                a = t["alarm"]
                msg = t["mesaj"]
                sent_any = False
                if a["kanal"] in {"telegram", "her_ikisi"}:
                    ok, err = telegram_gonder(msg)
                    sent_any = sent_any or ok
                    store.add_history(a["id"], a["kod"], msg, "telegram", "ok" if ok else "hata", err)
                if a["kanal"] in {"email", "her_ikisi"}:
                    cfg = None
                    if a.get("hedef"):
                        cfg = {
                            "host": os.getenv("SMTP_HOST"),
                            "port": os.getenv("SMTP_PORT"),
                            "user": os.getenv("SMTP_USER"),
                            "password": os.getenv("SMTP_PASSWORD"),
                            "from": os.getenv("SMTP_FROM"),
                            "to": a.get("hedef"),
                            "tls": os.getenv("SMTP_TLS", "starttls"),
                        }
                    ok, err = eposta_gonder(f"BIST Alarm: {a['kod']}", msg, ayarlar=cfg)
                    sent_any = sent_any or ok
                    store.add_history(a["id"], a["kod"], msg, "email", "ok" if ok else "hata", err)
                if sent_any:
                    st.write(f"✅ {a['kod']} alarmı gönderildi")
                else:
                    st.write(f"⚠️ {a['kod']} alarmı tetiklendi ancak kanal gönderimi başarısız")

    if c_test.button("Test bildirimi gönder", use_container_width=True):
        test_msg = (
            f"<b>Test Bildirimi</b>\n"
            f"Hisse: <b>{symbol}</b>\n"
            f"Zaman: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
            f"Yatırım tavsiyesi değildir."
        )
        ok_t, err_t = telegram_gonder(test_msg)
        ok_e, err_e = eposta_gonder("BIST Alarm Test", test_msg)
        if ok_t or ok_e:
            st.success("Test bildirimi en az bir kanaldan gönderildi.")
        else:
            st.error(f"Test başarısız. Telegram: {err_t} | E-posta: {err_e}")

    st.subheader("Alarm Geçmişi")
    history = store.list_history(limit=200)
    if history:
        hdf = pd.DataFrame(history)
        st.dataframe(hdf, use_container_width=True, hide_index=True)
        st.download_button("Geçmiş CSV indir", data=hdf.to_csv(index=False).encode("utf-8-sig"), file_name="alarm_gecmisi.csv", mime="text/csv")
    else:
        st.info("Henüz alarm geçmişi yok.")

    legal_warning()


with tab7:
    render_bilanco_trendi_tab(symbol)
