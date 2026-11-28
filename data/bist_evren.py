# BIST30 listesi (tam)
BIST30 = [
    "AKBNK", "ALARK", "ARCLK", "ASELS", "ASTOR", "BIMAS", "DOHOL", "EKGYO", "ENKAI", "EREGL",
    "FROTO", "GARAN", "GUBRF", "HEKTS", "ISCTR", "KCHOL", "KOZAL", "KRDMD", "ODAS", "OYAKC",
    "PETKM", "PGSUS", "SAHOL", "SASA", "SISE", "TCELL", "THYAO", "TOASO", "TUPRS", "YKBNK",
]

# BIST100 için pratik evren (BIST30 + sık işlem gören ek hisseler)
BIST100 = sorted(set(BIST30 + [
    "AEFES", "AGHOL", "AKCNS", "AKFGY", "AKFYE", "AKSA", "ALFAS", "ANSGR", "ARDYZ", "AYDEM",
    "BERA", "BORLS", "BRISA", "CCOLA", "CIMSA", "DOAS", "ECILC", "EGEEN", "ENJSA", "ENERY",
    "GENIL", "GESAN", "GLYHO", "HALKB", "ISGYO", "KARSN", "KONTR", "MAVI", "MGROS", "MPARK",
    "ODINE", "OTKAR", "QUAGR", "SOKM", "TABGD", "TAVHL", "TEZOL", "TKFEN", "TTKOM", "VAKBN",
    "VESBE", "VESTL", "YEOTK", "ZOREN", "BRSAN", "CANTE", "SELEC", "ULKER", "CWENE", "SMRTG",
]))

UNIVERSES = {
    "BIST30": BIST30,
    "BIST100": BIST100,
}
