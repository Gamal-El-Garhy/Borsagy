from datetime import UTC, datetime, timedelta
from io import BytesIO

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.adapters.data.excel_portfolio import ExcelPortfolioAdapter
from src.adapters.notifications.telegram_bot import TelegramBotAdapter
from src.adapters.persistence.sqlalchemy_repo import SqlAlchemyRepository
from src.advisor.position_advisor import PositionAdvisor
from src.api.main import ApiServices, create_app
from src.backtesting.engine import BacktestEngine
from src.domain.models import (
    Candle,
    GeopoliticalAlert,
    PaperTrade,
    SettlementType,
    SignalDirection,
    TechnicalSignal,
)
from src.domain.ports import IMarketDataProvider, INewsProvider, ISignalStrategy
from src.domain.watchlist import STARTER_STOCKS
from src.pipeline.runner import PipelineRunner
from src.portfolio.manager import PortfolioManager
from src.strategies.engine import StrategyEngine


class StaticMarketDataProvider(IMarketDataProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, datetime, datetime]] = []
        now = datetime.now(UTC)
        self.candles: dict[str, list[Candle]] = {}
        for stock in STARTER_STOCKS:
            bounds = stock.reference_bounds
            price = sum(bounds) / 2 if bounds else 100.0
            self.candles[stock.ticker] = [
                Candle(
                    ticker=stock.ticker,
                    timestamp=now - timedelta(days=9 - index),
                    timeframe="1d",
                    open=price,
                    high=price * 1.01,
                    low=price * 0.99,
                    close=price,
                    volume=10000.0,
                )
                for index in range(10)
            ]

    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[Candle]:
        self.calls.append((ticker, timeframe, start, end))
        return [
            candle
            for candle in self.candles.get(ticker, [])
            if start <= candle.timestamp <= end
        ]


class TestNewsProvider(INewsProvider):
    def fetch(
        self,
        topics: list[str],
        as_of: datetime,
    ) -> list[GeopoliticalAlert]:
        return [
            GeopoliticalAlert("TMGH.CA", True, "Regional risk"),
        ]


class BuyStrategy(ISignalStrategy):
    def evaluate(self, context) -> TechnicalSignal:
        ticker = context[-1].ticker if context else ""
        direction = SignalDirection.BUY if context else SignalDirection.HOLD
        return TechnicalSignal(ticker, direction, 0.8, "Test strategy")


def build_test_services() -> tuple[ApiServices, StaticMarketDataProvider]:
    repository = SqlAlchemyRepository("sqlite:///:memory:")
    provider = StaticMarketDataProvider()
    strategy_engine = StrategyEngine([BuyStrategy()])
    services = ApiServices(
        repository=repository,
        market_data=provider,
        news_provider=TestNewsProvider(),
        strategy_engine=strategy_engine,
        pipeline_runner=PipelineRunner(),
        advisor=PositionAdvisor(),
        backtest_engine=BacktestEngine(strategy_engine),
        portfolio_manager=PortfolioManager(),
        excel_adapter=ExcelPortfolioAdapter(repository),
        settlement_types={stock.ticker: SettlementType.T2 for stock in STARTER_STOCKS},
    )
    return services, provider


def test_fastapi_endpoints_and_exact_backtest_slice():
    services, provider = build_test_services()
    client = TestClient(create_app(services))
    try:
        assert client.get("/health").json() == {"status": "ok"}
        stocks = client.get("/stocks").json()
        assert len(stocks) == 8
        assert stocks[0]["shariah_status"] == "EGX33_VERIFIED"
        assert len(client.get("/scan").json()) == 8

        advice = client.post(
            "/advise",
            json={"ticker": "TMGH.CA", "entry_price": 100.0},
        )
        assert advice.status_code == 200
        assert advice.json()["warning_banners"] == ["RED: GEOPOLITICAL HIGH RISK"]

        candle_slice = provider.candles["TMGH.CA"][-5:]
        start = candle_slice[0].timestamp
        end = candle_slice[-1].timestamp
        response = client.post(
            "/backtest",
            json={
                "ticker": "TMGH.CA",
                "timeframe": "1d",
                "start": start.isoformat(),
                "end": end.isoformat(),
            },
        )
        assert response.status_code == 200
        assert response.json()["ticker"] == "TMGH.CA"
        assert provider.calls[-1] == ("TMGH.CA", "1d", start, end)

        added = client.post(
            "/portfolio",
            json={"ticker": "TMGH.CA", "quantity": 2, "entry_price": 100},
        )
        assert added.status_code == 201
        trade_id = added.json()["id"]
        summary = client.get("/portfolio")
        assert summary.status_code == 200
        assert summary.json()["total_market_value"] > 0

        closed = client.patch(
            f"/portfolio/{trade_id}/close",
            json={"exit_price": 110},
        )
        assert closed.status_code == 200
        assert closed.json()["status"] == "CLOSED"

        imported = client.post(
            "/portfolio/import",
            files={
                "file": (
                    "holdings.csv",
                    b"ticker,quantity,entry_price\nETEL,2,50\n",
                    "text/csv",
                )
            },
        )
        assert imported.status_code == 200
        assert imported.json()[0]["ticker"] == "ETEL.CA"
        exported = client.get("/portfolio/export?format=csv")
        assert exported.status_code == 200
        assert b"ticker,quantity,entry_price" in exported.content
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_excel_portfolio_arabic_english_import_and_export_round_trip():
    repository = SqlAlchemyRepository("sqlite:///:memory:")
    adapter = ExcelPortfolioAdapter(repository)
    opened_at = datetime(2026, 12, 4, tzinfo=UTC)
    try:
        english = b"ticker,quantity,entry_price\nTMGH,2,100\n"
        imported_english = adapter.import_file("holdings.csv", english, opened_at)
        assert imported_english[0].ticker == "TMGH.CA"
        assert imported_english[0].quantity == pytest.approx(2)

        excel_buffer = BytesIO()
        pd.DataFrame(
            [{"السهم": "ETEL", "الكمية": 3, "سعر الشراء": 50}],
        ).to_excel(excel_buffer, index=False, engine="openpyxl")
        imported_arabic = adapter.import_file(
            "holdings.xlsx",
            excel_buffer.getvalue(),
            opened_at,
        )
        assert imported_arabic[0].ticker == "ETEL.CA"
        assert imported_arabic[0].entry_price == pytest.approx(50)

        all_holdings = repository.get_paper_trades()
        for file_format in ("csv", "xlsx"):
            content, _, filename = adapter.export_file(all_holdings, file_format)
            parsed = adapter.parse_file(filename, content, opened_at)
            assert [(trade.ticker, trade.quantity) for trade in parsed] == [
                (trade.ticker, trade.quantity) for trade in all_holdings
            ]
    finally:
        repository.close()


def test_portfolio_manager_concentration_shariah_and_geopolitical_warnings():
    repository = SqlAlchemyRepository("sqlite:///:memory:")
    try:
        manager = PortfolioManager()
        holdings = [
            PaperTrade(
                ticker="TMGH.CA",
                quantity=4,
                entry_price=90,
                opened_at=datetime(2026, 12, 1, tzinfo=UTC),
            ),
            PaperTrade(
                ticker="ETEL.CA",
                quantity=1,
                entry_price=80,
                opened_at=datetime(2026, 12, 1, tzinfo=UTC),
            ),
        ]
        summary = manager.summarize(
            holdings,
            {"TMGH.CA": 100.0, "ETEL.CA": 100.0},
            [GeopoliticalAlert("ETEL.CA", True, "Sector risk")],
        )

        assert summary.total_market_value == pytest.approx(500.0)
        assert summary.cost_basis == pytest.approx(440.0)
        assert summary.net_pnl_egp < 60.0
        assert summary.shariah_breakdown["EGX33_VERIFIED"] == pytest.approx(100.0)
        assert any("TMGH.CA" in warning for warning in summary.concentration_warnings)
        assert any("Real Estate" in warning for warning in summary.concentration_warnings)
        assert any("HIGH RISK" in warning and "ETEL.CA" in warning
                   for warning in summary.concentration_warnings)
    finally:
        repository.close()


def test_telegram_bilingual_check_scan_and_daily_summary_formatting():
    bot = TelegramBotAdapter(web_dashboard_url="https://borsagy.example")
    advice = {
        "ticker": "BIOC.CA",
        "action_code": "HOLD_TRAILING_STOP",
        "net_pnl_pct": 4.25,
        "shariah_status": "NON_EGX33_UNVERIFIED",
        "warning_banners": ["RED: GEOPOLITICAL HIGH RISK"],
    }
    english = bot.format_check(advice, "EN")
    arabic = bot.format_check(advice, "AR")
    scan = bot.format_scan(
        [
            {
                "ticker": "TMGH.CA",
                "direction": "BUY",
                "confidence": 0.8,
                "shariah_status": "EGX33_VERIFIED",
                "warning_banners": [],
            }
        ],
        "EN",
    )
    daily = bot.format_daily_summary(
        {"total_market_value": 1200, "net_pnl_egp": 25, "concentration_warnings": []},
    )

    assert "BIOC.CA" in english and "RED:" in english
    assert "السهم" in arabic and "BIOC.CA" in arabic
    assert "TMGH.CA: BUY" in scan
    assert "https://borsagy.example" in daily
