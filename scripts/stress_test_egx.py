import tracemalloc
from datetime import datetime, timedelta
from time import perf_counter

from src.adapters.data.composite_provider import CompositeMarketDataProvider
from src.adapters.data.tradingview_adapter import TradingViewAdapter
from src.adapters.data.yfinance_adapter import YFinanceAdapter
from src.domain.watchlist import EGX100_TICKERS
from src.pipeline.batch_scanner import BatchScanner


def main() -> None:
    provider = CompositeMarketDataProvider(
        YFinanceAdapter(),
        TradingViewAdapter(),
    )
    end = datetime.now().astimezone()
    start = end - timedelta(days=365)

    def evaluate(ticker: str) -> object:
        candles = provider.get_candles(ticker, "1d", start, end)
        if not candles:
            raise RuntimeError("No candle data")
        return candles[-1]

    tracemalloc.start()
    started = perf_counter()
    result = BatchScanner(evaluate, max_workers=8).scan(EGX100_TICKERS)
    elapsed = perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    succeeded = result["succeeded"]
    failed = result["failed"]
    print(f"Total elapsed seconds: {elapsed:.3f}")
    print(f"Stocks/sec: {len(EGX100_TICKERS) / elapsed:.2f}")
    print(f"Succeeded/Failed: {succeeded}/{failed}")
    print(f"Peak memory MB: {peak / 1024 / 1024:.2f}")


if __name__ == "__main__":
    main()
