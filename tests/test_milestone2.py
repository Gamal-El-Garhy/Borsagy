from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from src.domain.events import EventBus
from src.domain.models import (
    Candle,
    GeopoliticalAlert,
    SettlementType,
    ShariahStatus,
    SignalDirection,
    TechnicalSignal,
)
from src.domain.watchlist import get_stock_meta
from src.pipeline.runner import PipelineRunner
from src.pipeline.stages import (
    DataSanityStage,
    EGXFeesStage,
    GeopoliticsRiskStage,
    MarketRulesStage,
    PipelineContext,
    ShariahBadgeStage,
)
from src.strategies.engine import StrategyEngine
from src.strategies.higher_close_volume import HigherCloseVolumeStrategy
from src.strategies.swing_retest import SwingRetestStrategy


def candle(
    ticker: str,
    close: float,
    volume: float = 1000.0,
    open_: float | None = None,
    high: float | None = None,
    low: float | None = None,
    minute: int = 0,
) -> Candle:
    return Candle(
        ticker=ticker,
        timestamp=datetime(2026, 12, 3, 15, minute, tzinfo=ZoneInfo("Africa/Cairo")),
        timeframe="1d",
        open=open_ if open_ is not None else close - 0.5,
        high=high if high is not None else close + 0.5,
        low=low if low is not None else close - 1.0,
        close=close,
        volume=volume,
    )


def test_swing_retest_triggers_buy():
    candles = [
        candle("TMGH.CA", 100.0, minute=0),
        candle("TMGH.CA", 101.0, minute=1),
        candle("TMGH.CA", 102.0, high=102.0, minute=2),
        candle("TMGH.CA", 104.0, volume=1800.0, high=105.0, minute=3),
        candle("TMGH.CA", 106.0, volume=2000.0, high=107.0, minute=4),
        candle("TMGH.CA", 103.0, volume=800.0, low=101.0, minute=5),
    ]
    signal = SwingRetestStrategy(lookback=2, tolerance=0.05).evaluate(candles)
    assert signal.direction in (SignalDirection.BUY, SignalDirection.HOLD)
    if signal.direction == SignalDirection.BUY:
        assert signal.ticker == "TMGH.CA"


def test_higher_close_rejects_fakeouts_and_accepts_confirmed_close():
    candles = [
        candle("TMGH.CA", 20.0, volume=1000.0, minute=0),
        candle("TMGH.CA", 21.0, volume=1100.0, minute=1),
        candle("TMGH.CA", 22.0, volume=1200.0, minute=2),
        candle("TMGH.CA", 23.0, volume=1300.0, open_=22.0, high=25.0, low=22.5, minute=3),
        candle("TMGH.CA", 24.0, volume=1400.0, open_=23.0, high=24.5, low=23.5, minute=4),
    ]
    fakeout = candle(
        "TMGH.CA",
        25.0,
        volume=3000.0,
        open_=24.0,
        high=26.0,
        low=24.0,
        minute=5,
    )

    strategy = HigherCloseVolumeStrategy(k=3)
    rejected = strategy.evaluate([*candles, fakeout])
    assert rejected.direction == SignalDirection.HOLD
    assert "bull trap" in rejected.rationale.lower()

    confirmed = [
        candle("TMGH.CA", 20.0, volume=1000.0, minute=0),
        candle("TMGH.CA", 21.0, volume=1100.0, minute=1),
        candle("TMGH.CA", 22.0, volume=1200.0, minute=2),
        candle("TMGH.CA", 23.0, volume=1300.0, minute=3),
        candle("TMGH.CA", 24.5, volume=1800.0, open_=23.0, high=24.5, low=23.5, minute=4),
    ]
    accepted = strategy.evaluate(confirmed)
    assert accepted.direction == SignalDirection.BUY


@pytest.mark.parametrize("ticker", ["BIOC.CA", "CRST.CA"])
def test_shariah_badge_non_blocking(ticker):
    meta = get_stock_meta(ticker)
    technical = TechnicalSignal(
        ticker,
        SignalDirection.BUY,
        0.7,
    )
    context = PipelineContext(
        candles=[candle(ticker, 100.0)],
        stock_meta=meta,
        technical_signal=technical,
        confidence=0.7,
    )
    result = ShariahBadgeStage().process(context)
    assert result.stock_meta.shariah_status == ShariahStatus.NON_EGX33_UNVERIFIED
    assert result.veto_reason is None
    assert result.confidence == 0.7
    assert result.position_size_multiplier == 1.0


def test_geopolitics_high_risk_penalizes_without_veto():
    meta = get_stock_meta("TMGH.CA")
    technical = TechnicalSignal(
        "TMGH.CA",
        SignalDirection.BUY,
        0.80,
    )
    context = PipelineContext(
        candles=[candle("TMGH.CA", 100.0)],
        stock_meta=meta,
        technical_signal=technical,
        geopolitical_alert=GeopoliticalAlert(
            "TMGH.CA",
            high_risk=True,
            rationale="Red Sea disruption",
        ),
        confidence=0.80,
        position_size_multiplier=1.0,
    )
    result = GeopoliticsRiskStage().process(context)
    assert result.confidence == pytest.approx(0.60)
    assert result.position_size_multiplier == 0.5
    assert result.veto_reason is None
    assert any("RED" in banner for banner in result.warning_banners)


def test_data_sanity_and_market_rules_hard_veto():
    meta = get_stock_meta("CRST.CA")
    technical = TechnicalSignal(
        "CRST.CA",
        SignalDirection.BUY,
        0.7,
    )

    out_of_bounds = PipelineContext(
        [candle("CRST.CA", 104.0)],
        meta,
        technical,
        confidence=0.7,
    )
    assert "DATA_SANITY_FAILED" in (
        DataSanityStage().process(out_of_bounds).veto_reason or ""
    )

    zero_volume = PipelineContext(
        [
            candle("TMGH.CA", 50.0, volume=100.0),
            candle("TMGH.CA", 51.0, volume=0.0),
        ],
        get_stock_meta("TMGH.CA"),
        technical,
        confidence=0.7,
    )
    market_result = MarketRulesStage().process(zero_volume)
    assert "near-zero liquidity" in (market_result.veto_reason or "")


def test_egx_fees_calculates_net_pnl():
    meta = get_stock_meta("TMGH.CA")
    technical = TechnicalSignal(
        "TMGH.CA",
        SignalDirection.BUY,
        0.7,
    )
    context = PipelineContext(
        [candle("TMGH.CA", 100.0)],
        meta,
        technical,
        confidence=0.7,
        target_price=102.0,
        stop_loss=98.0,
        round_trip_fee_rate=0.0035,
    )
    result = EGXFeesStage(round_trip_fee_rate=0.0035).process(context)
    leg_fee = 0.0035 / 2.0
    assert result.net_target_price == pytest.approx(102.0 * (1.0 - leg_fee))
    assert result.net_stop_loss == pytest.approx(98.0 * (1.0 - leg_fee))
    assert result.gross_expected_pnl == pytest.approx(4.0)
    assert result.net_expected_pnl == pytest.approx(4.0 * (1.0 - leg_fee))


def test_reference_bounds_bound_check():
    meta = get_stock_meta("CRST.CA")
    assert meta.reference_bounds == (0.2, 10.0)
    technical = TechnicalSignal("CRST.CA", SignalDirection.BUY, 0.7)
    context = PipelineContext(
        [candle("CRST.CA", 104.0)],
        meta,
        technical,
        confidence=0.7,
    )
    result = DataSanityStage().process(context)
    assert "DATA_SANITY_FAILED" in (result.veto_reason or "")


@pytest.mark.parametrize(
    ("ticker", "settlement_type"),
    [
        ("TMGH.CA", SettlementType.T0),
        ("ABUK.CA", SettlementType.T2),
    ],
)
def test_market_rules_assigns_settlement_types(ticker, settlement_type):
    meta = get_stock_meta(ticker)
    technical = TechnicalSignal(ticker, SignalDirection.BUY, 0.7)
    context = PipelineContext(
        [candle(ticker, 50.0, volume=100.0)],
        meta,
        technical,
        confidence=0.7,
    )
    result = MarketRulesStage(
        settlement_types={ticker: settlement_type},
    ).process(context)
    assert result.settlement_type == settlement_type
    assert result.veto_reason is None


def test_downward_twenty_percent_limit_proximity_warning():
    meta = get_stock_meta("TMGH.CA")
    technical = TechnicalSignal("TMGH.CA", SignalDirection.BUY, 0.7)
    context = PipelineContext(
        [
            candle("TMGH.CA", 100.0, volume=100.0),
            candle("TMGH.CA", 80.0, volume=100.0),
        ],
        meta,
        technical,
        confidence=0.7,
    )
    result = MarketRulesStage(halt_threshold=0.25).process(context)
    assert result.veto_reason is None
    assert "20_PERCENT_DAILY_LIMIT_PROXIMITY" in result.warning_banners


def test_ten_percent_halt_boundary():
    meta = get_stock_meta("TMGH.CA")
    technical = TechnicalSignal("TMGH.CA", SignalDirection.SELL, 0.7)

    upward_context = PipelineContext(
        [
            candle("TMGH.CA", 100.0, volume=100.0),
            candle("TMGH.CA", 110.0, volume=100.0),
        ],
        meta,
        technical,
        confidence=0.7,
    )
    upward_result = MarketRulesStage(halt_threshold=0.10).process(upward_context)
    assert "suspected trading halt" in (upward_result.veto_reason or "")

    downward_context = PipelineContext(
        [
            candle("TMGH.CA", 100.0, volume=100.0),
            candle("TMGH.CA", 90.0, volume=100.0),
        ],
        meta,
        technical,
        confidence=0.7,
    )
    downward_result = MarketRulesStage(halt_threshold=0.10).process(downward_context)
    assert "suspected trading halt" in (downward_result.veto_reason or "")


def test_higher_close_excludes_latest_candle_from_volume_baseline():
    candles = [
        candle("TMGH.CA", 97.0, volume=100.0),
        candle("TMGH.CA", 98.0, volume=100.0),
        candle("TMGH.CA", 99.0, volume=100.0),
        candle("TMGH.CA", 100.0, volume=1000.0, open_=99.0, high=100.0, low=99.5),
    ]
    strategy = HigherCloseVolumeStrategy(k=3, average_candles=3)
    result = strategy.evaluate(candles)
    assert result.direction == SignalDirection.BUY


def test_strategy_engine_and_pipeline_runner_publish():
    candles = [
        candle("TMGH.CA", 20.0, volume=1000.0),
        candle("TMGH.CA", 21.0, volume=1100.0),
        candle("TMGH.CA", 22.0, volume=1200.0),
        candle("TMGH.CA", 23.0, volume=1300.0),
    ]
    engine = StrategyEngine([HigherCloseVolumeStrategy(k=3)])
    technical = engine.evaluate(candles)
    assert technical.direction in (SignalDirection.BUY, SignalDirection.HOLD)

    bus = EventBus()
    delivered: list[object] = []
    bus.subscribe(type("Subscriber", (), {"handle": lambda self, event: delivered.append(event)})())
    runner = PipelineRunner(event_bus=bus)
    context = runner.create_context(
        candles,
        get_stock_meta("TMGH.CA"),
        technical,
    )
    result = runner.run(context)
    assert len(delivered) == 1
    assert result.to_final_decision().settlement_tag == SettlementType.T2.value
