from utils.formatting import kisalt, normalize_symbol, fiyat, tr


def test_tr_format():
    assert tr(1707.5) == "1.707,50"


def test_kisalt_milyar():
    assert "Milyar" in kisalt(48_500_000_000)


def test_fiyat_suffix():
    assert fiyat(12.3).endswith(" TL")


def test_normalize_symbol():
    assert normalize_symbol("thyao.is") == "THYAO"
