import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from utils.formatting import tr


def price_chart(df, analysis, chart_type="Mum"):
    view = df.tail(252)
    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.62, 0.19, 0.19],
        vertical_spacing=0.03,
    )

    if chart_type == "Mum":
        fig.add_trace(
            go.Candlestick(
                x=view.index,
                open=view["Open"],
                high=view["High"],
                low=view["Low"],
                close=view["Close"],
                increasing_line_color="#16a34a",
                decreasing_line_color="#dc2626",
                name="Fiyat",
            ),
            row=1,
            col=1,
        )
    elif chart_type == "Alan":
        fig.add_trace(
            go.Scatter(x=view.index, y=view["Close"], fill="tozeroy", line=dict(color="#2563eb"), name="Kapanış"),
            row=1,
            col=1,
        )
    else:
        fig.add_trace(go.Scatter(x=view.index, y=view["Close"], line=dict(color="#2563eb"), name="Kapanış"), row=1, col=1)

    ma50_view = analysis["ma50_s"].reindex(view.index)
    ma200_view = analysis["ma200_s"].reindex(view.index)
    rsi_view = analysis["rsi_seri"].reindex(view.index)

    fig.add_trace(go.Scatter(x=view.index, y=ma50_view, line=dict(color="#2563eb", width=1.6), name="MA50"), row=1, col=1)
    fig.add_trace(go.Scatter(x=view.index, y=ma200_view, line=dict(color="#dc2626", width=1.6), name="MA200"), row=1, col=1)

    for i, p in enumerate(analysis["direnc"][:4]):
        fig.add_hline(y=p, line=dict(color="#dc2626", dash="dot", width=1), row=1, col=1,
                      annotation_text=f"R{i+1}", annotation_font_color="#dc2626", annotation_font_size=9)
    for i, p in enumerate(analysis["destek"][:3]):
        fig.add_hline(y=p, line=dict(color="#16a34a", dash="dot", width=1), row=1, col=1,
                      annotation_text=f"D{i+1}", annotation_font_color="#16a34a", annotation_font_size=9,
                      annotation_position="bottom right")

    bar_colors = np.where(view["Close"] >= view["Open"], "#16a34a", "#dc2626")
    fig.add_trace(go.Bar(x=view.index, y=view["Volume"], marker_color=bar_colors, name="Hacim"), row=2, col=1)
    fig.add_trace(go.Scatter(x=view.index, y=rsi_view, line=dict(color="#7c3aed", width=1.4), name="RSI14"), row=3, col=1)

    for y in (30, 70):
        fig.add_hline(y=y, line=dict(color="#8f8f8f", dash="dash", width=1), row=3, col=1)

    fig.update_layout(
        height=650,
        margin=dict(l=8, r=8, t=8, b=8),
        showlegend=False,
        xaxis_rangeslider_visible=False,
        dragmode=False,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#d7deea"),
    )
    fig.update_yaxes(title_text="TL", row=1, col=1, gridcolor="rgba(128,128,128,0.2)")
    fig.update_yaxes(title_text="Hacim", row=2, col=1, gridcolor="rgba(128,128,128,0.2)")
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=3, col=1, gridcolor="rgba(128,128,128,0.2)")
    fig.update_xaxes(gridcolor="rgba(128,128,128,0.2)")
    return fig


def normalized_compare_chart(price_map, benchmark_series=None):
    fig = go.Figure()
    for symbol, series in price_map.items():
        clean = series.dropna()
        if len(clean) == 0:
            continue
        norm = clean / clean.iloc[0] * 100
        fig.add_trace(go.Scatter(x=norm.index, y=norm.values, mode="lines", name=symbol))

    if benchmark_series is not None and len(benchmark_series.dropna()) > 0:
        ref = benchmark_series.dropna()
        ref_n = ref / ref.iloc[0] * 100
        fig.add_trace(go.Scatter(x=ref_n.index, y=ref_n.values, mode="lines", name="XU100", line=dict(width=3, dash="dash")))

    fig.update_layout(height=460, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="Baz 100", xaxis_title="Tarih")
    return fig


def equity_curve_chart(bt_data):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=bt_data.index, y=bt_data["equity_strategy"], name="MA Strateji", line=dict(color="#2563eb", width=2)))
    fig.add_trace(go.Scatter(x=bt_data.index, y=bt_data["equity_buy_hold"], name="Al-Tut", line=dict(color="#dc2626", width=2, dash="dash")))
    fig.update_layout(height=400, margin=dict(l=8, r=8, t=8, b=8), yaxis_title="Portföy Değeri")
    return fig


def _year_labels(df: pd.DataFrame):
    return df["Yıl"].astype(str).tolist()


def _fmt(values, d=2):
    out = []
    for v in values:
        out.append(tr(v, d))
    return out


def fk_pddd_grafigi(df: pd.DataFrame):
    x = _year_labels(df)
    fk_vals = df.get("F/K")
    pd_vals = df.get("PD/DD")
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(
            x=x,
            y=fk_vals,
            mode="lines+markers",
            name="F/K",
            customdata=_fmt(fk_vals, 2),
            hovertemplate="Yıl: %{x}<br>F/K: %{customdata}<extra></extra>",
            line=dict(color="#2563eb", width=2),
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=pd_vals,
            mode="lines+markers",
            name="PD/DD",
            customdata=_fmt(pd_vals, 2),
            hovertemplate="Yıl: %{x}<br>PD/DD: %{customdata}<extra></extra>",
            line=dict(color="#dc2626", width=2),
        ),
        secondary_y=True,
    )
    fig.update_yaxes(title_text="F/K", secondary_y=False)
    fig.update_yaxes(title_text="PD/DD", secondary_y=True)
    fig.update_layout(height=340, margin=dict(l=8, r=8, t=8, b=8), xaxis_title="Yıl")
    return fig


def roe_grafigi(df: pd.DataFrame):
    x = _year_labels(df)
    roe_vals = df.get("ROE") * 100
    roa_vals = df.get("ROA") * 100
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=x,
            y=roe_vals,
            name="ROE",
            marker_color="#16a34a",
            customdata=_fmt(roe_vals, 1),
            hovertemplate="Yıl: %{x}<br>ROE: %{customdata}%<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=roa_vals,
            name="ROA",
            mode="lines+markers",
            line=dict(color="#7c3aed", width=2),
            customdata=_fmt(roa_vals, 1),
            hovertemplate="Yıl: %{x}<br>ROA: %{customdata}%<extra></extra>",
        )
    )
    fig.add_hline(y=0, line=dict(color="#9ca3af", dash="dash", width=1))
    fig.update_layout(height=340, margin=dict(l=8, r=8, t=8, b=8), xaxis_title="Yıl", yaxis_title="%")
    return fig


def marj_grafigi(df: pd.DataFrame):
    x = _year_labels(df)
    net_vals = df.get("Net Marj") * 100
    fav_vals = df.get("FAVÖK Marj") * 100
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=net_vals, mode="lines+markers", name="Net Marj", line=dict(color="#2563eb", width=2), customdata=_fmt(net_vals, 1), hovertemplate="Yıl: %{x}<br>Net Marj: %{customdata}%<extra></extra>"))
    fig.add_trace(go.Scatter(x=x, y=fav_vals, mode="lines+markers", name="FAVÖK Marj", line=dict(color="#f59e0b", width=2), customdata=_fmt(fav_vals, 1), hovertemplate="Yıl: %{x}<br>FAVÖK Marj: %{customdata}%<extra></extra>"))
    fig.update_layout(height=340, margin=dict(l=8, r=8, t=8, b=8), xaxis_title="Yıl", yaxis_title="%")
    return fig


def buyume_grafigi(df: pd.DataFrame):
    x = _year_labels(df)
    fig = go.Figure()
    metrics = ["Gelir", "Net Kâr", "FAVÖK", "Özkaynak"]
    colors = ["#2563eb", "#dc2626", "#16a34a", "#7c3aed"]
    for m, c in zip(metrics, colors):
        s = pd.to_numeric(df.get(m), errors="coerce")
        first_valid = s.dropna()
        if first_valid.empty or first_valid.iloc[0] == 0:
            norm = pd.Series([np.nan] * len(s))
        else:
            norm = s / first_valid.iloc[0] * 100
        fig.add_trace(go.Scatter(x=x, y=norm, mode="lines+markers", name=m, line=dict(color=c, width=2), customdata=_fmt(norm, 1), hovertemplate=f"Yıl: %{{x}}<br>{m} Endeks: %{{customdata}}<extra></extra>"))
    fig.update_layout(height=340, margin=dict(l=8, r=8, t=8, b=8), xaxis_title="Yıl", yaxis_title="İlk Yıl=100")
    return fig


def borc_grafigi(df: pd.DataFrame):
    x = _year_labels(df)
    ratio_vals = df.get("Borç/Özkaynak")
    fcf_vals = df.get("Serbest Nakit Akışı")
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=x, y=ratio_vals, mode="lines+markers", name="Borç/Özkaynak", line=dict(color="#ef4444", width=2), customdata=_fmt(ratio_vals, 2), hovertemplate="Yıl: %{x}<br>Borç/Özkaynak: %{customdata}<extra></extra>"), secondary_y=False)
    fig.add_trace(go.Bar(x=x, y=fcf_vals, name="Serbest Nakit Akışı", marker_color="#14b8a6", customdata=_fmt(fcf_vals, 0), hovertemplate="Yıl: %{x}<br>Serbest Nakit Akışı: %{customdata}<extra></extra>"), secondary_y=True)
    fig.update_yaxes(title_text="Borç/Özkaynak", secondary_y=False)
    fig.update_yaxes(title_text="Serbest Nakit Akışı", secondary_y=True)
    fig.update_layout(height=340, margin=dict(l=8, r=8, t=8, b=8), xaxis_title="Yıl")
    return fig


def _bos_figur(mesaj, height=130):
    fig = go.Figure()
    fig.add_annotation(text=mesaj, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False, font=dict(color="#6b7280"))
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(visible=False), yaxis=dict(visible=False),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return fig


def _gecerli_sayi(x):
    try:
        return x is not None and not np.isnan(float(x)) and not np.isinf(float(x))
    except (TypeError, ValueError):
        return False


def sektor_barchart(hisse_deger, medyan, min_v, max_v, metrik_adi, hisse_kodu, yuzde=False):
    """Yatay mini bar: gri min-max aralığı, kırmızı medyan çizgisi, mavi hisse işareti."""
    if not all(_gecerli_sayi(v) for v in (medyan, min_v, max_v)):
        return _bos_figur(f"{metrik_adi}: sektör verisi yok (—)")
    k = 100.0 if yuzde else 1.0
    ek = "%" if yuzde else ""
    lo, hi, med = float(min_v) * k, float(max_v) * k, float(medyan) * k
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=[metrik_adi], x=[max(hi - lo, 1e-9)], base=[lo], orientation="h", width=0.25,
        marker=dict(color="rgba(148,163,184,0.55)"), name="Sektör aralığı",
        hovertemplate=f"Sektör aralığı: {tr(lo, 1)}{ek} – {tr(hi, 1)}{ek}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        y=[metrik_adi], x=[med], mode="markers", name="Sektör medyanı",
        marker=dict(symbol="line-ns", size=28, line=dict(color="#dc2626", width=3), color="#dc2626"),
        hovertemplate=f"Sektör medyanı: {tr(med, 2)}{ek}<extra></extra>",
    ))
    xs = [lo, hi, med]
    if _gecerli_sayi(hisse_deger):
        hv = float(hisse_deger) * k
        xs.append(hv)
        fig.add_trace(go.Scatter(
            y=[metrik_adi], x=[hv], mode="markers", name=hisse_kodu,
            marker=dict(symbol="square", size=14, color="#2563eb", line=dict(color="#ffffff", width=1)),
            hovertemplate=f"{hisse_kodu}: {tr(hv, 2)}{ek}<extra></extra>",
        ))
    pad = (max(xs) - min(xs)) * 0.08 or 1.0
    fig.update_layout(
        height=120, margin=dict(l=10, r=10, t=24, b=10), showlegend=False, barmode="overlay",
        title=dict(text=f"{metrik_adi} — {hisse_kodu} vs sektör", font=dict(size=12), x=0.0),
        xaxis=dict(range=[min(xs) - pad, max(xs) + pad], ticksuffix=ek, separatethousands=True),
        yaxis=dict(showticklabels=False), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def sektor_radar(hisse_serisi, medyan_serisi, metrik_adlari, hisse_kodu, sektor_adi):
    """Radar: hisse/medyan oranı (mavi dolu) ve sektör medyanı = 1 (kırmızı noktalı)."""
    h = pd.Series(list(hisse_serisi), dtype="float64")
    m = pd.Series(list(medyan_serisi), dtype="float64")
    if h.isna().all() or m.isna().all():
        return _bos_figur("Radar için sektör verisi yok (—)", height=380)
    labels = list(metrik_adlari)
    h_txt = ["—" if np.isnan(v) else f"{tr(v, 2)}x" for v in h]
    theta = labels + labels[:1]
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=list(m.fillna(0)) + [m.fillna(0).iloc[0]], theta=theta, name=f"{sektor_adi} medyanı",
        line=dict(color="#dc2626", dash="dot", width=2), mode="lines",
        hovertemplate="%{theta}: sektör medyanı (1,00x)<extra></extra>",
    ))
    fig.add_trace(go.Scatterpolar(
        r=list(h.fillna(0)) + [h.fillna(0).iloc[0]], theta=theta, name=hisse_kodu, fill="toself",
        line=dict(color="#2563eb", width=2), fillcolor="rgba(37,99,235,0.30)",
        customdata=h_txt + h_txt[:1], hovertemplate="%{theta}: %{customdata} (medyana oran)<extra></extra>",
    ))
    rmax = max(1.5, float(np.nanmax(h.values)) * 1.1 if not h.isna().all() else 1.5)
    fig.update_layout(
        height=400, margin=dict(l=40, r=40, t=50, b=30),
        title=dict(text=f"{hisse_kodu} vs {sektor_adi} sektör medyanı (medyan = 1x)", font=dict(size=13)),
        polar=dict(radialaxis=dict(range=[0, rmax], tickformat=".1f")),
        legend=dict(orientation="h", y=-0.08), paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig
