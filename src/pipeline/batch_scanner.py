from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from time import perf_counter
from typing import Any


class BatchScanner:
    """Evaluate many tickers concurrently with per-ticker fault isolation."""

    def __init__(
        self,
        evaluator: Callable[[str], Any] | None = None,
        max_workers: int = 8,
        timeout_seconds: float = 15.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.evaluator = evaluator
        self.max_workers = max_workers
        self.timeout_seconds = timeout_seconds

    def scan(self, tickers: Sequence[str]) -> dict[str, Any]:
        evaluator = self.evaluator
        if evaluator is None:
            raise ValueError("A ticker evaluator is required")
        started = perf_counter()
        results: dict[str, Any] = {}
        failures: dict[str, str] = {}

        def evaluate(ticker: str) -> tuple[str, Any]:
            return ticker, evaluator(ticker)

        executor = ThreadPoolExecutor(max_workers=self.max_workers)
        try:
            futures = {
                executor.submit(evaluate, ticker): (ticker, perf_counter())
                for ticker in dict.fromkeys(tickers)
            }
            for future, (ticker, submitted_at) in futures.items():
                timeout = max(
                    0.0,
                    self.timeout_seconds - (perf_counter() - submitted_at),
                )
                try:
                    _, value = future.result(timeout=timeout)
                    results[ticker] = value
                except FutureTimeoutError as exc:
                    if future.done():
                        failures[ticker] = f"{type(exc).__name__}: {exc}"
                    else:
                        future.cancel()
                        failures[ticker] = (
                            f"TimeoutError: evaluation exceeded "
                            f"{self.timeout_seconds:g} seconds"
                        )
                except Exception as exc:
                    failures[ticker] = f"{type(exc).__name__}: {exc}"
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        elapsed = perf_counter() - started
        return {
            "results": results,
            "success": len(results),
            "succeeded": len(results),
            "failed": len(failures),
            "failure_count": len(failures),
            "failures": failures,
            "elapsed_seconds": elapsed,
            "elapsed": elapsed,
        }

    batch_scan = scan
