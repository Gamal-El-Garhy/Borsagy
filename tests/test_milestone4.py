import time
from datetime import UTC, datetime, timedelta

import httpx
from fastapi.testclient import TestClient

from src.adapters.data.egx_indices_adapter import EGXIndicesAdapter
from src.api.main import create_app
from src.domain.models import Candle
from src.domain.ports import IMarketDataProvider, INewsProvider
from src.domain.watchlist import (
    EGX30_TICKERS,
    EGX33_SHARIAH_TICKERS,
    EGX70_TICKERS,
    EGX100_TICKERS,
    filter_stocks,
    get_stock_meta,
)
from src.pipeline.batch_scanner import BatchScanner


def test_full_index_catalog_and_filters():
    assert len(EGX100_TICKERS) >= 45
    assert "TMGH.CA" in EGX30_TICKERS
    assert "TMGH.CA" in EGX33_SHARIAH_TICKERS
    assert len(filter_stocks("EGX30")) == len(set(filter_stocks("EGX30")))
    shariah = filter_stocks("EGX100", shariah_only=True)
    assert shariah
    assert all(stock.ticker in EGX33_SHARIAH_TICKERS for stock in shariah)


def test_api_index_and_shariah_filters(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    app = create_app()
    services = app.state.services
    requested_indices: list[str] = []

    def fetch(index: str) -> tuple[str, ...]:
        requested_indices.append(index)
        return {
            "EGX30": ("DYNX.CA",),
            "EGX33": ("SHRX.CA",),
            "EGX70": ("DYN70.CA",),
            "EGX100": ("DYN100.CA",),
        }.get(index, ())

    monkeypatch.setattr(services.indices_adapter, "fetch", fetch)
    client = TestClient(app)
    egx30 = client.get("/stocks", params={"index": "EGX30"})
    egx33 = client.get("/stocks", params={"index": "EGX33", "shariah_only": True})
    egx70 = client.get("/stocks", params={"index": "EGX70"})
    egx100 = client.get("/stocks", params={"index": "EGX100"})
    assert egx30.status_code == 200
    assert len(egx30.json()) == len(set(EGX30_TICKERS)) + 1
    dynamic = next(row for row in egx30.json() if row["ticker"] == "DYNX.CA")
    assert dynamic["name_ar"] == dynamic["name_en"] == "DYNX.CA"
    assert egx33.status_code == 200
    assert any(row["ticker"] == "SHRX.CA" for row in egx33.json())
    assert all(row["shariah_status"] == "EGX33_VERIFIED" for row in egx33.json())
    assert any(row["ticker"] == "DYN70.CA" for row in egx70.json())
    assert any(row["ticker"] == "DYN100.CA" for row in egx100.json())
    assert requested_indices == ["EGX30", "EGX33", "EGX70", "EGX100"]
    assert client.post(
        "/auth/register",
        json={
            "email": "index-test@example.com",
            "password": "secure-password-1",
            "full_name": "Index Test",
        },
    ).status_code == 201
    login = client.post(
        "/auth/login",
        json={
            "email": "index-test@example.com",
            "password": "secure-password-1",
        },
    )
    assert login.status_code == 200
    added = client.post(
        "/portfolio",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        json={"ticker": "DYNX.CA", "quantity": 1, "entry_price": 5},
    )
    assert added.status_code == 201
    services.repository.close()


def test_egx_html_constituent_parser_and_fallback(monkeypatch):
    html = """
    <table><tr><td>TMGH</td><td>COMI.CA</td></tr>
    <tr><td>FWRY</td><td>UNKNOWN</td></tr></table>
    """
    parsed = EGXIndicesAdapter.parse_html(html)
    assert "TMGH.CA" in parsed
    assert "COMI.CA" in parsed
    assert "FWRY.CA" in parsed

    class FailingClient:
        def get(self, *args, **kwargs):
            raise httpx.ConnectError("offline")

    adapter = EGXIndicesAdapter(client=FailingClient())
    assert adapter.fetch("EGX30") == EGX30_TICKERS
    assert adapter.fetch("EGX70") == EGX70_TICKERS


def test_egx_adapter_parses_and_caches_dynamic_constituents():
    class Response:
        text = "<table><tr><td>NEWX</td></tr></table>"

        @staticmethod
        def raise_for_status():
            return None

    class CountingClient:
        calls = 0

        def get(self, *args, **kwargs):
            self.calls += 1
            return Response()

    client = CountingClient()
    adapter = EGXIndicesAdapter(client=client, cache_ttl=60)
    assert adapter.fetch("EGX30") == ("NEWX.CA",)
    assert adapter.fetch("EGX30") == ("NEWX.CA",)
    assert client.calls == 1


def test_stock_meta_has_bilingual_names_for_entire_catalog():
    stocks = filter_stocks("EGX100")
    assert len(stocks) >= 45
    assert all(stock.name_ar and stock.name_en for stock in stocks)
    names = {stock.ticker: (stock.name_ar, stock.name_en) for stock in stocks}
    assert names["BIOC.CA"] == ("جلاكسو سميثكلاين", "GlaxoSmithKline Egypt")
    assert names["ATQA.CA"] == (
        "مصر الوطنية للصلب - عتاقة",
        "Misr National Steel - Ataqa",
    )
    assert names["CRST.CA"] == ("كريست مارك للمقاولات", "Creast Mark Contracting")
    dynamic = get_stock_meta("NEWT")
    assert dynamic.ticker == "NEWT.CA"
    assert dynamic.name_ar == dynamic.name_en == "NEWT.CA"


def test_batch_scan_includes_latest_close_and_daily_change(monkeypatch):
    class StaticMarketData(IMarketDataProvider):
        def get_candles(self, ticker, timeframe, start, end):
            now = datetime.now(UTC)
            return [
                Candle(ticker, now - timedelta(days=1), timeframe, 10, 10, 10, 10, 100),
                Candle(ticker, now, timeframe, 11, 11, 11, 11, 100),
            ]

    class EmptyNewsProvider(INewsProvider):
        def fetch(self, topics, as_of):
            return []

    app = create_app()
    services = app.state.services
    services.market_data = StaticMarketData()
    services.news_provider = EmptyNewsProvider()
    monkeypatch.setattr(services.indices_adapter, "fetch", lambda index: ())
    response = TestClient(app).get("/scan", params={"index": "STARTER8"})
    assert response.status_code == 200
    result = next(row for row in response.json() if row["ticker"] == "TMGH.CA")
    assert result["last_close"] == 11
    assert result["daily_change_pct"] == 10
    services.repository.close()


def test_batch_scanner_concurrency_and_fault_isolation():
    def evaluate(ticker: str) -> str:
        if ticker == "BAD":
            raise RuntimeError("market unavailable")
        time.sleep(0.01)
        return ticker

    result = BatchScanner(evaluate, max_workers=4).scan(
        ["A", "BAD", "B", "C", "D"]
    )
    assert result["succeeded"] == 4
    assert result["failed"] == 1
    assert "BAD" in result["failures"]
    assert set(result["results"]) == {"A", "B", "C", "D"}


def test_batch_scanner_times_out_slow_ticker_without_waiting_for_pool_shutdown():
    def evaluate(ticker: str) -> str:
        time.sleep(0.2)
        return ticker

    started = time.perf_counter()
    result = BatchScanner(evaluate, timeout_seconds=0.02).scan(["SLOW"])

    assert result["failed"] == 1
    assert "TimeoutError" in result["failures"]["SLOW"]
    assert time.perf_counter() - started < 0.15
