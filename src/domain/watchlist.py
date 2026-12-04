from .models import ShariahStatus, StockMeta

STARTER_STOCKS: tuple[StockMeta, ...] = (
    StockMeta("TMGH.CA", "Real Estate", ShariahStatus.EGX33_VERIFIED, (20.0, 300.0)),
    StockMeta("ETEL.CA", "Telecommunications", ShariahStatus.EGX33_VERIFIED, (20.0, 350.0)),
    StockMeta("EGAL.CA", "Industrial", ShariahStatus.EGX33_VERIFIED, (50.0, 800.0)),
    StockMeta("ADIB.CA", "Banking", ShariahStatus.EGX33_VERIFIED, (10.0, 150.0)),
    StockMeta("EFIH.CA", "Financial Services", ShariahStatus.EGX33_VERIFIED, (5.0, 100.0)),
    StockMeta("ABUK.CA", "Chemicals", ShariahStatus.NON_EGX33_UNVERIFIED, (15.0, 200.0)),
    StockMeta("CRST.CA", "Construction", ShariahStatus.NON_EGX33_UNVERIFIED, (0.2, 10.0)),
    StockMeta(
        "BIOC.CA",
        "Healthcare and Pharmaceuticals",
        ShariahStatus.NON_EGX33_UNVERIFIED,
        (80.0, 1000.0),
    ),
)

STARTER_TICKERS: tuple[str, ...] = tuple(stock.ticker for stock in STARTER_STOCKS)


def get_stock_meta(ticker: str) -> StockMeta:
    for stock in STARTER_STOCKS:
        if stock.ticker == ticker:
            return stock
    raise KeyError(f"Unknown starter ticker: {ticker}")
