from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import perf_counter
from typing import Any


class BatchScanner:
    """Evaluate many tickers concurrently with per-ticker fault isolation."""

    def __init__(
        self,
        evaluator: Callable[[str], Any] | None = None,
        max_workers: int = 8,
    ) -> None:
        self.evaluator = evaluator
        self.max_workers = max_workers

    def scan(self, tickers: Sequence[str]) -> dict[str, Any]:
        evaluator = self.evaluator
        if evaluator is None:
            raise ValueError("A ticker evaluator is required")
        started = perf_counter()
        results: dict[str, Any] = {}
        failures: dict[str, str] = {}

        def evaluate(ticker: str) -> tuple[str, Any]:
            return ticker, evaluator(ticker)

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(evaluate, ticker): ticker
                for ticker in dict.fromkeys(tickers)
            }
            for future in as_completed(futures):
                ticker = futures[future]
                try:
                    _, value = future.result()
                    results[ticker] = value
                except Exception as exc:
                    failures[ticker] = f"{type(exc).__name__}: {exc}"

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
