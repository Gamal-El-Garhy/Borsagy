import re

from .models import ShariahStatus, StockMeta

COMPANY_NAMES_EN: dict[str, str] = {
    "ABUK.CA": "Abu Qir Fertilizers and Chemical Industries",
    "COMI.CA": "Commercial International Bank",
    "CRST.CA": "Arab Ceramic (Ceramica Remas)",
    "TMGH.CA": "Talaat Moustafa Group Holding",
    "ETEL.CA": "Telecom Egypt",
    "EGAL.CA": "Egypt Aluminum",
    "ADIB.CA": "Abu Dhabi Islamic Bank Egypt",
    "EFIH.CA": "e-Finance for Digital and Financial Investments",
    "FWRY.CA": "Fawry for Banking Technology and Electronic Payment",
    "ORAS.CA": "Orascom Construction",
    "MFPC.CA": "Misr Fertilizers Production Company",
    "HRHO.CA": "EFG Holding",
    "EAST.CA": "Eastern Company",
    "JUFO.CA": "Juhayna Food Industries",
    "PHDC.CA": "Palm Hills Development",
    "SKPC.CA": "Sidi Kerir Petrochemicals",
    "AMOC.CA": "Alexandria Mineral Oils Company",
    "ISPH.CA": "Ibnsina Pharma",
    "RMDA.CA": "Rameda Pharmaceuticals",
    "CLHO.CA": "Cleopatra Hospitals Group",
    "EFID.CA": "Edita Food Industries",
    "ORHD.CA": "Orascom Development Egypt",
    "HELI.CA": "Heliopolis Housing and Development",
    "EMFD.CA": "Emaar Misr for Development",
    "ALCN.CA": "Alexandria Container and Cargo Handling",
    "BTFH.CA": "Beltone Financial Holding",
    "GBCO.CA": "GB Corp",
    "CCAP.CA": "Qalaa Holdings",
    "RAYA.CA": "Raya Holding for Financial Investments",
    "MCQE.CA": "Misr Cement Qena",
    "VLMR.CA": "Valmore Holding",
    "ATQA.CA": "Atqa Company",
    "ARCC.CA": "Arabian Cement Company",
    "EGAS.CA": "Egyptian Natural Gas Company",
    "ETRS.CA": "Egyptian Transport and Commercial Services",
    "FAIT.CA": "Faisal Islamic Bank of Egypt",
    "ICFC.CA": "International Company for Investment and Development",
    "IFAP.CA": "International Agricultural Products",
    "LCSW.CA": "Lecico Egypt",
    "MASR.CA": "Madinet Masr for Housing and Development",
    "MPCO.CA": "Mansourah Poultry",
    "MTIE.CA": "MM Group for Industry and International Trade",
    "OCDI.CA": "Sixth of October Development and Investment",
    "ORWE.CA": "Oriental Weavers",
    "RACC.CA": "Raya Contact Center",
    "SAUD.CA": "Saudi Egyptian Investment and Finance",
    "BIOC.CA": "Cairo Pharmaceuticals and Chemical Industries",
}

COMPANY_NAMES_AR: dict[str, str] = {
    "ABUK.CA": "أبو قير للأسمدة والصناعات الكيماوية",
    "COMI.CA": "البنك التجاري الدولي",
    "CRST.CA": "العربية للخزف (سيراميكا ريماس)",
    "TMGH.CA": "مجموعة طلعت مصطفى القابضة",
    "ETEL.CA": "المصرية للاتصالات",
    "EGAL.CA": "مصر للألومنيوم",
    "ADIB.CA": "مصرف أبوظبي الإسلامي مصر",
    "EFIH.CA": "إي فاينانس للاستثمارات المالية والرقمية",
    "FWRY.CA": "فوري لتكنولوجيا البنوك والمدفوعات الإلكترونية",
    "ORAS.CA": "أوراسكوم كونستراكشون",
    "MFPC.CA": "مصر لإنتاج الأسمدة (موبكو)",
    "HRHO.CA": "إي إف جي القابضة",
    "EAST.CA": "الشركة الشرقية",
    "JUFO.CA": "جهينة للصناعات الغذائية",
    "PHDC.CA": "بالم هيلز للتعمير",
    "SKPC.CA": "سيدي كرير للبتروكيماويات",
    "AMOC.CA": "الإسكندرية للزيوت المعدنية",
    "ISPH.CA": "ابن سينا فارما",
    "RMDA.CA": "راميدا للأدوية",
    "CLHO.CA": "مجموعة مستشفيات كليوباترا",
    "EFID.CA": "إيديتا للصناعات الغذائية",
    "ORHD.CA": "أوراسكوم للتنمية مصر",
    "HELI.CA": "مصر الجديدة للإسكان والتعمير",
    "EMFD.CA": "إعمار مصر للتنمية",
    "ALCN.CA": "الإسكندرية لتداول الحاويات والبضائع",
    "BTFH.CA": "بلتون القابضة",
    "GBCO.CA": "جي بي كورب",
    "CCAP.CA": "القلعة للاستثمارات المالية",
    "RAYA.CA": "راية القابضة للاستثمارات المالية",
    "MCQE.CA": "مصر للأسمنت - قنا",
    "VLMR.CA": "فاليوور القابضة",
    "ATQA.CA": "أطلس للاستثمار والصناعات الغذائية",
    "ARCC.CA": "الشركة العربية للأسمنت",
    "EGAS.CA": "الشركة المصرية للغاز الطبيعي",
    "ETRS.CA": "المصرية لخدمات النقل والتجارة",
    "FAIT.CA": "بنك فيصل الإسلامي المصري",
    "ICFC.CA": "الدولية للتأجير التمويلي (إنكوليس)",
    "IFAP.CA": "الدولية للصناعات الزراعية",
    "LCSW.CA": "ليسيكو مصر",
    "MASR.CA": "مدينة مصر للإسكان والتعمير",
    "MPCO.CA": "المنصورة للدواجن",
    "MTIE.CA": "إم إم جروب للصناعة والتجارة العالمية",
    "OCDI.CA": "السادس من أكتوبر للتنمية والاستثمار",
    "ORWE.CA": "العربية لحليج الأقطان",
    "RACC.CA": "راية لخدمات مراكز الاتصالات",
    "SAUD.CA": "السعودية المصرية للاستثمار والتمويل",
    "BIOC.CA": "القاهرة للأدوية والصناعات الكيماوية",
}

STARTER_STOCKS: tuple[StockMeta, ...] = (
    StockMeta("TMGH.CA", "Real Estate", ShariahStatus.EGX33_VERIFIED, (20.0, 300.0),
              COMPANY_NAMES_AR["TMGH.CA"], COMPANY_NAMES_EN["TMGH.CA"]),
    StockMeta("ETEL.CA", "Telecommunications", ShariahStatus.EGX33_VERIFIED, (20.0, 350.0),
              COMPANY_NAMES_AR["ETEL.CA"], COMPANY_NAMES_EN["ETEL.CA"]),
    StockMeta("EGAL.CA", "Industrial", ShariahStatus.EGX33_VERIFIED, (50.0, 800.0),
              COMPANY_NAMES_AR["EGAL.CA"], COMPANY_NAMES_EN["EGAL.CA"]),
    StockMeta("ADIB.CA", "Banking", ShariahStatus.EGX33_VERIFIED, (10.0, 150.0),
              COMPANY_NAMES_AR["ADIB.CA"], COMPANY_NAMES_EN["ADIB.CA"]),
    StockMeta("EFIH.CA", "Financial Services", ShariahStatus.EGX33_VERIFIED, (5.0, 100.0),
              COMPANY_NAMES_AR["EFIH.CA"], COMPANY_NAMES_EN["EFIH.CA"]),
    StockMeta("ABUK.CA", "Chemicals", ShariahStatus.NON_EGX33_UNVERIFIED, (15.0, 200.0),
              COMPANY_NAMES_AR["ABUK.CA"], COMPANY_NAMES_EN["ABUK.CA"]),
    StockMeta("CRST.CA", "Construction", ShariahStatus.NON_EGX33_UNVERIFIED, (0.2, 10.0),
              COMPANY_NAMES_AR["CRST.CA"], COMPANY_NAMES_EN["CRST.CA"]),
    StockMeta(
        "BIOC.CA",
        "Healthcare and Pharmaceuticals",
        ShariahStatus.NON_EGX33_UNVERIFIED,
        (80.0, 1000.0),
        COMPANY_NAMES_AR["BIOC.CA"],
        COMPANY_NAMES_EN["BIOC.CA"],
    ),
)

STARTER_TICKERS: tuple[str, ...] = tuple(stock.ticker for stock in STARTER_STOCKS)

EGX30_TICKERS: tuple[str, ...] = (
    "ABUK.CA", "COMI.CA", "CRST.CA", "TMGH.CA", "ETEL.CA",
    "EGAL.CA", "ADIB.CA", "EFIH.CA", "FWRY.CA", "ORAS.CA",
    "MFPC.CA", "HRHO.CA", "EAST.CA", "JUFO.CA", "PHDC.CA",
    "SKPC.CA", "AMOC.CA", "ISPH.CA", "RMDA.CA", "CLHO.CA",
    "EFID.CA", "ORHD.CA", "HELI.CA", "EMFD.CA", "ALCN.CA",
    "BTFH.CA", "GBCO.CA", "CCAP.CA", "RAYA.CA", "MCQE.CA",
)

EGX33_SHARIAH_TICKERS: tuple[str, ...] = (
    "TMGH.CA", "ETEL.CA", "EGAL.CA", "ADIB.CA", "EFIH.CA",
    "FWRY.CA", "ORAS.CA", "MFPC.CA", "HRHO.CA", "EAST.CA",
    "JUFO.CA", "PHDC.CA", "SKPC.CA", "AMOC.CA", "ISPH.CA",
    "RMDA.CA", "CLHO.CA", "EFID.CA", "ORHD.CA", "HELI.CA",
    "EMFD.CA", "ALCN.CA", "BTFH.CA", "GBCO.CA", "CCAP.CA",
    "RAYA.CA", "MCQE.CA", "VLMR.CA", "ATQA.CA", "ARCC.CA",
    "EGAS.CA", "ETRS.CA", "FAIT.CA",
)

EGX100_TICKERS: tuple[str, ...] = (
    "ABUK.CA", "CRST.CA", "BIOC.CA", "TMGH.CA", "ETEL.CA",
    "EGAL.CA", "ADIB.CA", "EFIH.CA", "COMI.CA", "FWRY.CA",
    "ORAS.CA", "MFPC.CA", "HRHO.CA", "EAST.CA", "JUFO.CA",
    "PHDC.CA", "SKPC.CA", "AMOC.CA", "ISPH.CA", "RMDA.CA",
    "CLHO.CA", "EFID.CA", "ORHD.CA", "HELI.CA", "EMFD.CA",
    "ALCN.CA", "BTFH.CA", "GBCO.CA", "CCAP.CA", "RAYA.CA",
    "MCQE.CA", "VLMR.CA", "ATQA.CA", "ARCC.CA", "EGAS.CA",
    "ETRS.CA", "FAIT.CA", "ICFC.CA", "IFAP.CA", "LCSW.CA",
    "MASR.CA", "MPCO.CA", "MTIE.CA", "OCDI.CA", "ORWE.CA",
    "RACC.CA", "SAUD.CA",
)

# The local fallback is limited to catalog tickers; the live EGX roster may be larger.
EGX70_TICKERS: tuple[str, ...] = tuple(
    ticker for ticker in EGX100_TICKERS if ticker not in EGX30_TICKERS
) + EGX30_TICKERS

COMPANY_NAMES = COMPANY_NAMES_EN

SECTOR_OVERRIDES: dict[str, str] = {
    "COMI.CA": "Banking",
    "FWRY.CA": "Technology",
    "ORAS.CA": "Construction",
    "TMGH.CA": "Real Estate",
    "ETEL.CA": "Telecommunications",
    "EGAL.CA": "Industrial",
    "ADIB.CA": "Banking",
    "EFIH.CA": "Financial Services",
}

_ALL_BY_TICKER: dict[str, StockMeta] = {
    ticker: StockMeta(
        ticker,
        SECTOR_OVERRIDES.get(ticker, "EGX"),
        (
            ShariahStatus.EGX33_VERIFIED
            if ticker in EGX33_SHARIAH_TICKERS
            else ShariahStatus.NON_EGX33_UNVERIFIED
        ),
        (0.1, 5000.0),
        COMPANY_NAMES_AR[ticker],
        COMPANY_NAMES_EN[ticker],
    )
    for ticker in EGX100_TICKERS
}
for _starter in STARTER_STOCKS:
    _ALL_BY_TICKER[_starter.ticker] = _starter
ALL_STOCKS: tuple[StockMeta, ...] = tuple(_ALL_BY_TICKER.values())

INDEX_STOCKS: dict[str, tuple[str, ...]] = {
    "STARTER8": STARTER_TICKERS,
    "EGX30": EGX30_TICKERS,
    "EGX33": EGX33_SHARIAH_TICKERS,
    "EGX70": EGX70_TICKERS,
    "EGX100": EGX100_TICKERS,
}


def get_stock_meta(ticker: str) -> StockMeta:
    normalized = ticker.strip().upper()
    if normalized in _ALL_BY_TICKER:
        return _ALL_BY_TICKER[normalized]
    if not normalized.endswith(".CA"):
        normalized += ".CA"
    if not re.fullmatch(r"[A-Z][A-Z0-9]{1,7}", normalized.removesuffix(".CA")):
        raise KeyError(f"Invalid EGX ticker: {ticker}")
    return StockMeta(
        normalized,
        "EGX",
        ShariahStatus.NON_EGX33_UNVERIFIED,
        name_ar=normalized,
        name_en=normalized,
    )


def get_stocks_by_index(index: str = "STARTER8") -> tuple[StockMeta, ...]:
    tag = index.upper()
    if tag not in INDEX_STOCKS:
        raise ValueError(f"Unknown EGX index: {index}")
    return tuple(get_stock_meta(ticker) for ticker in INDEX_STOCKS[tag])


def filter_stocks(index: str = "STARTER8", shariah_only: bool = False) -> tuple[StockMeta, ...]:
    stocks = get_stocks_by_index(index)
    if shariah_only:
        return tuple(
            stock for stock in stocks
            if stock.shariah_status == ShariahStatus.EGX33_VERIFIED
        )
    return stocks
