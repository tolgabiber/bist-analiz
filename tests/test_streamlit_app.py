import os

from streamlit.testing.v1 import AppTest


def _run_app():
    os.environ["BIST_DEMO"] = "1"
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    return at


def test_app_tabs_render_without_exception():
    at = _run_app()
    assert len(at.exception) == 0
    assert len(at.tabs) == 7


def test_sektor_bolumu_entegre():
    at = _run_app()
    assert len(at.exception) == 0
    markdown = " ".join(m.value for m in at.markdown)
    assert "🏭 Sektör Karşılaştırması" in markdown  # Analiz Kartı kutusu + Bilanço Trendi başlığı
    assert "Sektör Konumu" in markdown  # Bilanço Trendi konum kartı
    assert "DEMO VERİ" in markdown
    assert "YATIRIM TAVSİYESİ DEĞİLDİR" in markdown
    errors = " ".join(e.value for e in at.error)
    assert "sektör medyanları sentetiktir" in errors
