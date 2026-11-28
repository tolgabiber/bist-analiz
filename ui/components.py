import streamlit as st


CSS = """
<style>
.block-container{padding-top:1rem;max-width:1300px}
.kutu{border:2px solid var(--renk);border-radius:10px;padding:10px 14px;margin-bottom:12px;background:var(--kutu-bg)}
.kutu h4{color:var(--renk);text-align:center;margin:0 0 8px;font-size:1.02rem;text-decoration:underline}
.kutu table{width:100%;border-collapse:collapse;font-size:.88rem}
.kutu td{padding:3px 4px;color:var(--metin);vertical-align:top}
.kutu td.k{font-weight:700;color:var(--renk);width:34px}
.kutu ul{margin:0;padding-left:18px;font-size:.88rem;color:var(--metin)}
.kutu li{margin-bottom:3px}
.kutu p{color:var(--metin)}
.baslik{font-size:2.2rem;font-weight:800;line-height:1;margin:0;color:var(--metin)}
.alt{font-weight:600;margin:4px 0 8px;color:var(--metin-soluk)}
.fiyat{font-size:1.6rem;font-weight:800;color:var(--metin)}
.uyari{border-top:2px solid #e0a800;padding-top:8px;font-size:.82rem;color:var(--metin)}
@media (max-width: 980px){
  .baslik{font-size:1.7rem}
  .fiyat{font-size:1.3rem}
}
:root{--kutu-bg:#ffffff;--metin:#151515;--metin-soluk:#303030}
@media (prefers-color-scheme: dark){
  :root{--kutu-bg:#121821;--metin:#e8edf5;--metin-soluk:#b8c0cc}
  .kutu{box-shadow:0 0 0 1px rgba(255,255,255,0.04) inset}
}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def box(title, color, content):
    return f'<div class="kutu" style="--renk:{color}"><h4>{title}</h4>{content}</div>'


def table(rows, key_col=False):
    html = "<table>"
    for row in rows:
        if key_col:
            html += f'<tr><td class="k">{row[0]}</td><td>{row[1]}</td><td>{row[2]}</td></tr>'
        else:
            html += f"<tr><td>{row[0]}</td><td style='text-align:right;font-weight:600'>{row[1]}</td></tr>"
    return html + "</table>"


def bullet(items, prefix=""):
    return "<ul>" + "".join(f"<li>{prefix}{i}</li>" for i in items) + "</ul>"


def legal_warning():
    st.markdown(
        '<div class="uyari">⚠️ <b>YATIRIM TAVSİYESİ DEĞİLDİR.</b> Bu uygulama yalnızca eğitim ve '
        'analiz amaçlıdır. Veriler gecikmeli olabilir; nihai karar yatırımcının sorumluluğundadır.</div>',
        unsafe_allow_html=True,
    )
