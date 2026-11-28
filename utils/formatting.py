import numpy as np

TR_HARF = str.maketrans("İIıŞşĞğÜüÖöÇç", "IIISSGGUUOOCC")


def normalize_symbol(text: str) -> str:
    if not text:
        return ""
    return text.strip().upper().translate(TR_HARF).replace(".IS", "")


def tr(x, d=2):
    """Sayıyı Türkçe biçimde yazar: 1707.5 -> 1.707,50"""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def kisalt(x):
    """Büyük sayıları kısaltır: 48,5 Milyar"""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    for bolen, ek in ((1e9, " Milyar"), (1e6, " Milyon"), (1e3, " Bin")):
        if abs(x) >= bolen:
            return tr(x / bolen, 2) + ek
    return tr(x, 0)


def fiyat(x):
    return tr(x, 2) + " TL"


def ratio_to_percent(x, digits=1):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return f"%{tr(x, digits)}"
