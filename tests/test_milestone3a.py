from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from src.adapters.data import macro_news_adapter
from src.adapters.data.macro_news_adapter import MacroNewsAdapter
from src.adapters.persistence.orm_models import (
    Base,
    CandleRow,
    PaperTradeRow,
    SignalLogRow,
    StockRow,
)
from src.adapters.persistence.sqlalchemy_repo import SqlAlchemyRepository
from src.advisor.position_advisor import PositionAdvisor
from src.backtesting.engine import BacktestEngine
from src.domain.models import (
    Candle,
    FinalDecision,
    GeopoliticalAlert,
    PaperTrade,
    SettlementType,
    ShariahStatus,
    SignalDirection,
    TechnicalSignal,
)
from src.domain.ports import ISignalStrategy
from src.domain.watchlist import get_stock_meta


def make_candle(
    index: int,
    *,
    ticker: str = "TMGH.CA",
    open_price: float = 10.0,
    high: float = 10.0,
    low: float = 10.0,
    close: float = 10.0,
    volume: float = 100.0,
) -> Candle:
    return Candle(
        ticker=ticker,
        timestamp=datetime(2026, 12, 1, tzinfo=UTC) + timedelta(days=index),
        timeframe="1d",
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def test_sqlalchemy_repository_schema_seeding_upsert_and_foreign_keys():
    repository = SqlAlchemyRepository("sqlite:///:memory:")
    try:
        assert set(Base.metadata.tables) == {
            "stocks",
            "candles",
            "signal_logs",
            "paper_trades",
            "users",
            "starred_stocks",
        }
        with repository.session_factory() as session:
            assert session.scalar(select(func.count()).select_from(StockRow)) == 8
            assert session.scalar(select(func.count()).select_from(CandleRow)) == 0
            assert any(
                index.columns.keys() == ["created_at"]
                for index in SignalLogRow.__table__.indexes
            )
            assert any(
                index.columns.keys() == ["timestamp"]
                for index in CandleRow.__table__.indexes
            )
            assert any(
                index.columns.keys() == ["opened_at"]
                for index in PaperTradeRow.__table__.indexes
            )

        with repository.session_factory.begin() as session:
            stock = session.get(StockRow, "TMGH.CA")
            assert stock is not None
            stock.sector = "Outdated sector"
            stock.shariah_status = "NON_EGX33_UNVERIFIED"
            stock.settlement_type = "T2"
            stock.min_bound = 1.0
            stock.max_bound = 2.0
        repository._seed_stocks({"TMGH.CA": SettlementType.T0})
        with repository.session_factory() as session:
            stock = session.get(StockRow, "TMGH.CA")
            assert stock is not None
            assert stock.sector == get_stock_meta("TMGH.CA").sector
            assert stock.shariah_status == ShariahStatus.EGX33_VERIFIED.value
            assert stock.settlement_type == SettlementType.T0.value
            assert stock.min_bound == pytest.approx(20.0)
            assert stock.max_bound == pytest.approx(300.0)

        candle = make_candle(0)
        repository.upsert_candle(candle)
        repository.upsert_candle(
            Candle(
                ticker=candle.ticker,
                timestamp=candle.timestamp,
                timeframe=candle.timeframe,
                open=10.2,
                high=11.0,
                low=9.9,
                close=10.8,
                volume=120.0,
            )
        )
        result = repository.get_candles(
            "TMGH.CA",
            "1d",
            candle.timestamp,
            candle.timestamp,
        )
        assert len(result) == 1
        assert result[0].close == pytest.approx(10.8)
        with repository.session_factory() as session:
            assert session.scalar(select(func.count()).select_from(CandleRow)) == 1
            assert session.scalar(select(func.count()).select_from(SignalLogRow)) == 0
            assert session.scalar(select(func.count()).select_from(PaperTradeRow)) == 0

        unknown = Candle(
            ticker="UNKNOWN.CA",
            timestamp=candle.timestamp,
            timeframe="1d",
            open=10.0,
            high=11.0,
            low=9.0,
            close=10.5,
            volume=100.0,
        )
        with pytest.raises(IntegrityError):
            repository.upsert_candle(unknown)

        decision = FinalDecision(
            ticker="TMGH.CA",
            direction=SignalDirection.BUY,
            confidence=0.8,
            position_size_multiplier=1.0,
            shariah_status=ShariahStatus.EGX33_VERIFIED,
            settlement_type=SettlementType.T2,
        )
        signal_id = repository.save_signal(decision)
        invalid_decision = FinalDecision(
            ticker="UNKNOWN.CA",
            direction=SignalDirection.BUY,
            confidence=0.8,
            position_size_multiplier=1.0,
            shariah_status=ShariahStatus.NON_EGX33_UNVERIFIED,
            settlement_type=SettlementType.T2,
        )
        with pytest.raises(IntegrityError):
            repository.save_signal(invalid_decision)
        with repository.session_factory() as session:
            assert session.scalar(select(func.count()).select_from(SignalLogRow)) == 1

        trade = PaperTrade(
            ticker="TMGH.CA",
            signal_id=signal_id,
            entry_price=10.0,
            quantity=2.0,
            opened_at=candle.timestamp,
        )
        invalid_trade = PaperTrade(
            ticker="TMGH.CA",
            signal_id=999999,
            entry_price=10.0,
            quantity=2.0,
            opened_at=candle.timestamp,
        )
        with pytest.raises(IntegrityError):
            repository.save_paper_trade(invalid_trade)
        assert invalid_trade.id is None
        with repository.session_factory() as session:
            assert session.scalar(select(func.count()).select_from(PaperTradeRow)) == 0
        assert repository.save_paper_trade(trade) > 0
        assert repository.get_paper_trades("TMGH.CA")[0].signal_id == signal_id
    finally:
        repository.close()


class FirstBarBuyStrategy(ISignalStrategy):
    def __init__(self) -> None:
        self.visible_lengths: list[int] = []

    def evaluate(self, context: object) -> TechnicalSignal:
        candles = cast(Sequence[Candle], context)
        self.visible_lengths.append(len(candles))
        ticker = candles[-1].ticker
        direction = SignalDirection.BUY if len(candles) == 1 else SignalDirection.HOLD
        return TechnicalSignal(ticker, direction, 0.9)


def test_backtester_zero_lookahead_next_open_fees_and_metrics():
    candles = [
        make_candle(0, open_price=9.5, high=10.1, low=9.0, close=10.0),
        make_candle(1, open_price=10.0, high=10.1, low=9.9, close=10.0),
        make_candle(2, open_price=10.1, high=10.3, low=10.0, close=10.25),
        make_candle(3, open_price=10.2, high=10.3, low=10.1, close=10.2),
    ]
    strategy = FirstBarBuyStrategy()
    report = BacktestEngine(strategy, target_pct=0.02, stop_pct=0.02).run(candles)

    assert strategy.visible_lengths == [1]
    assert report.total_trades == 1
    trade = report.trades[0]
    assert trade.entry_timestamp == candles[1].timestamp
    assert trade.entry_price == 10.0
    assert trade.exit_timestamp == candles[2].timestamp
    assert trade.exit_price == pytest.approx(10.2)
    expected_pnl = 10.2 * (1 - 0.00175) - 10.0 * (1 + 0.00175)
    assert trade.net_pnl_egp == pytest.approx(expected_pnl)
    assert trade.net_return_pct == pytest.approx(expected_pnl / 10.0175 * 100)
    assert report.win_rate == 100.0
    assert report.total_net_return_pct == pytest.approx(trade.net_return_pct)
    assert report.max_drawdown_pct == pytest.approx(
        (1.0 - 1.0 / (1.0 + 0.00175)) * 100.0
    )
    assert report.profit_factor == float("inf")
    assert trade.exit_reason == "TARGET"


def test_backtester_stop_loss_exit():
    candles = [
        make_candle(0, high=10.2, low=9.8),
        make_candle(1, open_price=10.0, high=10.1, low=9.7, close=9.9),
        make_candle(2, open_price=9.9, high=10.0, low=9.8, close=9.9),
    ]
    report = BacktestEngine(
        FirstBarBuyStrategy(),
        target_pct=0.02,
        stop_pct=0.02,
    ).run(candles)

    assert report.total_trades == 1
    assert report.trades[0].exit_reason == "STOP_LOSS"
    assert report.trades[0].exit_price == pytest.approx(9.8)
    assert report.trades[0].net_pnl_egp < 0


class TwoTradeBuyStrategy(ISignalStrategy):
    def evaluate(self, context: object) -> TechnicalSignal:
        candles = cast(Sequence[Candle], context)
        direction = (
            SignalDirection.BUY
            if len(candles) in {1, 4}
            else SignalDirection.HOLD
        )
        return TechnicalSignal(candles[-1].ticker, direction, 0.9)


def test_backtester_compounds_multiple_trades_and_daily_metrics():
    candles = [
        make_candle(0),
        make_candle(1, open_price=10.0, high=10.1, low=9.9),
        make_candle(2, open_price=10.0, high=10.3, low=9.9),
        make_candle(3),
        make_candle(4, open_price=10.0, high=10.1, low=9.9),
        make_candle(5, open_price=10.0, high=10.3, low=9.9),
    ]
    report = BacktestEngine(
        TwoTradeBuyStrategy(),
        target_pct=0.02,
        stop_pct=0.02,
        risk_free_rate=0.02,
    ).run(candles)

    assert report.total_trades == 2
    assert report.trades[0].exit_reason == "TARGET"
    assert report.trades[1].exit_reason == "TARGET"
    trade_return = report.trades[0].net_return_pct / 100.0
    expected_compounded_return = ((1.0 + trade_return) ** 2 - 1.0) * 100.0
    assert report.trades[1].net_return_pct == pytest.approx(
        report.trades[0].net_return_pct
    )
    assert report.total_net_return_pct == pytest.approx(expected_compounded_return)
    assert report.max_drawdown_pct == pytest.approx(
        (1.0 - 1.0 / (1.0 + 0.00175)) * 100.0
    )
    assert report.sharpe_ratio > 0.0


def test_backtester_sharpe_uses_daily_equity_returns_and_sqrt_252():
    candles = [
        make_candle(0),
        make_candle(1, open_price=10.0, high=10.1, low=9.9),
        make_candle(2, open_price=10.0, high=10.3, low=9.9),
        make_candle(3),
        make_candle(4, open_price=10.0, high=10.1, low=9.9),
        make_candle(5, open_price=10.0, high=10.1, low=9.7),
    ]
    report = BacktestEngine(
        TwoTradeBuyStrategy(),
        target_pct=0.02,
        stop_pct=0.02,
        risk_free_rate=0.01,
    ).run(candles)

    returns = [trade.net_return_pct / 100.0 for trade in report.trades]
    daily_equity = [
        1.0,
        1.0,
        1.0 / 1.00175,
        1.0 + returns[0],
        1.0 + returns[0],
        (1.0 + returns[0]) / 1.00175,
        (1.0 + returns[0]) * (1.0 + returns[1]),
    ]
    daily_returns = [
        current / previous - 1.0
        for previous, current in zip(
            daily_equity,
            daily_equity[1:],
            strict=False,
        )
    ]
    excess_returns = [value - 0.01 / 252.0 for value in daily_returns]
    mean_excess = sum(excess_returns) / len(excess_returns)
    variance = sum((value - mean_excess) ** 2 for value in excess_returns) / (
        len(excess_returns) - 1
    )

    assert report.trades[0].exit_reason == "TARGET"
    assert report.trades[1].exit_reason == "STOP_LOSS"
    assert report.total_net_return_pct == pytest.approx((daily_equity[-1] - 1) * 100)
    assert report.sharpe_ratio == pytest.approx(
        mean_excess / (variance ** 0.5) * (252.0 ** 0.5)
    )


def _advice_candles(final_close: float) -> list[Candle]:
    closes = [10.0, 9.0, 8.0, 9.0, 10.0, 12.0, 11.0, 10.0, final_close]
    return [
        make_candle(
            index,
            close=close,
            open_price=close - 0.2,
            high=close + (1.0 if index == 5 else 0.2),
            low=close - 1.0,
            ticker="BIOC.CA",
        )
        for index, close in enumerate(closes)
    ]


def test_position_advisor_profit_loss_and_badge():
    meta = get_stock_meta("BIOC.CA")
    advisor = PositionAdvisor(
        settlement_types={"BIOC.CA": SettlementType.T0},
    )
    profit = advisor.advise("BIOC.CA", 9.0, _advice_candles(10.0), meta)
    loss = advisor.advise("BIOC.CA", 10.5, _advice_candles(10.0), meta)

    assert profit.gross_pnl_pct > 0
    assert profit.net_pnl_pct < profit.gross_pnl_pct
    assert loss.gross_pnl_pct < 0
    assert profit.shariah_status == ShariahStatus.NON_EGX33_UNVERIFIED
    assert profit.settlement_type == SettlementType.T0
    assert profit.nearest_support is not None
    assert profit.next_resistance_target is not None
    assert profit.suggested_trailing_stop is not None


def test_position_advisor_support_break_and_geopolitical_warning():
    candles = _advice_candles(6.0)
    meta = get_stock_meta("BIOC.CA")
    advice = PositionAdvisor().advise(
        "BIOC.CA",
        9.0,
        candles,
        meta,
        geopolitical_alert=GeopoliticalAlert("BIOC.CA", True, "Regional risk"),
    )

    assert advice.action_code == "CAUTION_SUPPORT_BREAK"
    assert "RED: GEOPOLITICAL HIGH RISK" in advice.warning_banners
    assert advice.nearest_support is None or advice.nearest_support < candles[-1].close


def test_position_advisor_trailing_stop_when_no_support_below_price():
    advice = PositionAdvisor(trailing_stop_pct=0.10).advise(
        "BIOC.CA",
        9.0,
        _advice_candles(6.0),
        get_stock_meta("BIOC.CA"),
    )

    assert advice.nearest_support is None
    assert advice.suggested_trailing_stop == pytest.approx(5.4)


def test_macro_rss_parsing_and_sector_impact(monkeypatch):
    rss = b"""<?xml version="1.0"?>
    <rss><channel><item>
      <title>Red Sea tension and fertilizer prices rise</title>
      <link>https://news.example/item</link>
      <description>Shipping through the Red Sea and fertilizer exports affected</description>
      <pubDate>Fri, 04 Dec 2026 10:00:00 GMT</pubDate>
    </item></channel></rss>"""

    class FakeResponse:
        content = rss

        def raise_for_status(self) -> None:
            return None

    def fake_get(url: str, timeout: float) -> FakeResponse:
        assert url == "https://news.example/rss"
        assert timeout == 3.0
        return FakeResponse()

    monkeypatch.setattr(macro_news_adapter.requests, "get", fake_get)
    adapter = MacroNewsAdapter(["https://news.example/rss"], timeout=3.0)
    items = adapter.fetch(
        ["Red Sea", "fertilizer"],
        datetime(2026, 12, 4, 12, tzinfo=UTC),
    )

    alerts_by_ticker = {alert.ticker: alert for alert in items}
    assert alerts_by_ticker["ABUK.CA"].high_risk
    assert alerts_by_ticker["EGAL.CA"].high_risk
    assert "Red Sea" in alerts_by_ticker["ABUK.CA"].rationale
    assert "TMGH.CA" not in alerts_by_ticker


def test_macro_rss_retries_transient_timeout(monkeypatch):
    rss = b"<rss><channel><item><title>Red Sea tension</title></item></channel></rss>"
    calls = 0

    class FakeResponse:
        content = rss

        def raise_for_status(self) -> None:
            return None

    def fake_get(url: str, timeout: float) -> FakeResponse:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise macro_news_adapter.requests.Timeout("transient timeout")
        return FakeResponse()

    monkeypatch.setattr(macro_news_adapter.requests, "get", fake_get)
    alerts = MacroNewsAdapter(
        ["https://news.example/rss"],
        max_retries=2,
    ).fetch(["Red Sea"], datetime(2026, 12, 4, tzinfo=UTC))

    assert calls == 3
    assert any(alert.ticker == "EGAL.CA" for alert in alerts)


def test_macro_rss_http_error_is_logged_without_retry(monkeypatch, caplog):
    response = SimpleNamespace(status_code=404)
    error = macro_news_adapter.requests.HTTPError("not found")
    error.response = response
    calls = 0

    def fake_get(url: str, timeout: float):
        nonlocal calls
        calls += 1
        raise error

    monkeypatch.setattr(macro_news_adapter.requests, "get", fake_get)
    alerts = MacroNewsAdapter(["https://news.example/missing"]).fetch(
        ["Red Sea"],
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert alerts == []
    assert calls == 1
    assert "Unable to fetch RSS feed" in caplog.text


@pytest.mark.parametrize(
    ("content", "expected_log"),
    [
        (b"<rss><channel><item>", "Unable to parse RSS feed"),
        (b"<rss><channel /></rss>", None),
    ],
)
def test_macro_rss_malformed_and_empty_feeds(monkeypatch, caplog, content, expected_log):
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        @property
        def content(self) -> bytes:
            return content

    monkeypatch.setattr(
        macro_news_adapter.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(),
    )
    alerts = MacroNewsAdapter(["https://news.example/rss"]).fetch(
        ["Red Sea"],
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert alerts == []
    if expected_log is not None:
        assert expected_log in caplog.text


def test_macro_rss_deduplicates_items_across_feeds(monkeypatch):
    content = b"""<rss><channel><item>
      <title>Red Sea shipping disruption</title>
      <link>https://news.example/story/123/?utm_source=feed</link>
      <description>Shipping through the Red Sea</description>
    </item></channel></rss>"""

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        @property
        def content(self) -> bytes:
            return content

    monkeypatch.setattr(
        macro_news_adapter.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(),
    )
    alerts = MacroNewsAdapter(
        ["https://feed-one.example/rss", "https://feed-two.example/rss"]
    ).fetch(["Red Sea"], datetime(2026, 12, 4, tzinfo=UTC))

    assert len(alerts) == 2
    assert {alert.ticker for alert in alerts} == {"ABUK.CA", "EGAL.CA"}
    assert all(alert.rationale == "Red Sea shipping disruption" for alert in alerts)
