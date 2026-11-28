import hashlib

import numpy as np
import pandas as pd


def _seed(symbol: str) -> int:
    return int(hashlib.md5(symbol.encode("utf-8")).hexdigest()[:8], 16)


def demo_fundamentals(symbol: str, years: int = 5) -> pd.DataFrame:
    """Demo mod için deterministik 5 yıllık sentetik bilanço/fınansal veri üretir."""
    rng = np.random.default_rng(_seed(symbol))
    current_year = pd.Timestamp.today().year
    year_labels = [str(current_year - i - 1) for i in range(years)][::-1]

    base_revenue = float(25e9 + (_seed(symbol) % 70) * 1e9)
    growth = 0.06 + ((_seed(symbol) % 9) / 100)
    debt_trend = 0.45 + ((_seed(symbol) % 25) / 100)
    margin_base = 0.11 + ((_seed(symbol) % 8) / 100)

    data = []
    shares = float(350e6 + (_seed(symbol) % 400) * 1e6)
    assets = float(base_revenue * 1.45)
    equity = float(base_revenue * 0.48)

    for i, y in enumerate(year_labels):
        revenue = base_revenue * ((1 + growth) ** i) * (1 + rng.normal(0, 0.03))
        gross_profit = revenue * (0.32 + rng.normal(0, 0.02))
        operating_income = revenue * (0.16 + rng.normal(0, 0.02))
        ebitda = revenue * (margin_base + rng.normal(0, 0.02))

        # Bazı kodlarda dönemsel zarar senaryosu
        if (_seed(symbol) + i) % 7 == 0:
            net_income = revenue * (-0.03 + rng.normal(0, 0.01))
        else:
            net_income = revenue * (margin_base * 0.7 + rng.normal(0, 0.015))

        assets = assets * (1 + 0.05 + rng.normal(0, 0.02))
        equity = equity * (1 + 0.06 + rng.normal(0, 0.025))
        total_debt = max(assets * debt_trend * (1 + rng.normal(0, 0.05)), 0)
        cash = max(revenue * (0.06 + rng.normal(0, 0.01)), 0)
        fcf = revenue * (0.09 + rng.normal(0, 0.02))

        if (_seed(symbol) + i) % 10 == 0:
            fcf = revenue * (-0.02 + rng.normal(0, 0.01))

        shares = shares * (1 + rng.normal(0, 0.01))
        current_assets = assets * (0.42 + rng.normal(0, 0.03))
        current_liabilities = assets * (0.26 + rng.normal(0, 0.03))

        close_price = max((equity / max(shares, 1)) * (0.9 + rng.normal(0, 0.15)), 1.0)

        data.append(
            {
                "Yıl": y,
                "Net Kâr": float(net_income),
                "Gelir": float(revenue),
                "Brüt Kâr": float(gross_profit),
                "Faaliyet Kârı": float(operating_income),
                "FAVÖK": float(ebitda),
                "Toplam Varlık": float(assets),
                "Özkaynak": float(equity),
                "Toplam Borç": float(total_debt),
                "Nakit": float(cash),
                "Serbest Nakit Akışı": float(fcf),
                "Dolaşımdaki Pay": float(shares),
                "Dönen Varlıklar": float(current_assets),
                "Kısa Vadeli Yükümlülük": float(current_liabilities),
                "Yıl Sonu Fiyat": float(close_price),
            }
        )

    return pd.DataFrame(data)
