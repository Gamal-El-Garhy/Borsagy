from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from src.adapters.data.composite_provider import CompositeMarketDataProvider
from src.adapters.data.tradingview_adapter import TradingViewAdapter
from src.adapters.data.yfinance_adapter import YFinanceAdapter
from src.domain.events import EventBus
from src.domain.models import (
    Candle,
    FinalDecision,
    SettlementType,
    ShariahStatus,
    SignalDirection,
)
from src.domain.ports import IEventSubscriber
from src.domain.watchlist import STARTER_STOCKS, STARTER_TICKERS


class RecordingSubscriber(IEventSubscriber):
    def __init__(self) -> None:
        self.events = []

    def handle(self, event) -> None:
        self.events.append(event)


def test_domain_model_creation_and_event_bus_delivery():
    decision = FinalDecision(
        ticker="TMGH.CA",
        direction=SignalDirection.BUY,
        confidence=0.72,
        position_size_multiplier=0.8,
        shariah_status=ShariahStatus.EGX33_VERIFIED,
        settlement_type=SettlementType.T2,
        warning_banners=["GEOPOLITICS_HIGH_RISK"],
    )
    bus = EventBus()
    subscriber = RecordingSubscriber()

    bus.subscribe(subscriber)
    bus.publish(decision)

    assert subscriber.events == [decision]
    assert decision.settlement_tag == "T2"
    assert decision.warning_banners == ["GEOPOLITICS_HIGH_RISK"]


def test_watchlist_completeness_and_exact_badges():
    assert len(STARTER_STOCKS) == 8
    assert set(STARTER_TICKERS) == {
        "TMGH.CA",
        "ETEL.CA",
        "EGAL.CA",
        "ADIB.CA",
        "EFIH.CA",
        "ABUK.CA",
        "CRST.CA",
        "BIOC.CA",
    }

    verified = {
        stock.ticker for stock in STARTER_STOCKS
        if stock.shariah_status == ShariahStatus.EGX33_VERIFIED
    }
    unverified = {
        stock.ticker for stock in STARTER_STOCKS
        if stock.shariah_status == ShariahStatus.NON_EGX33_UNVERIFIED
    }
    assert verified == {"TMGH.CA", "ETEL.CA", "EGAL.CA", "ADIB.CA", "EFIH.CA"}
    assert unverified == {"ABUK.CA", "CRST.CA", "BIOC.CA"}
    assert all(stock.sector for stock in STARTER_STOCKS)


def test_yfinance_adapter_normalizes_piastres(monkeypatch):
    index = pd.DatetimeIndex(["2026-12-01", "2026-12-02"])
    frame = pd.DataFrame(
        {
            "Open": [5000.0, 5100.0],
            "High": [5200.0, 5300.0],
            "Low": [4900.0, 5000.0],
            "Close": [5100.0, 5200.0],
            "Volume": [1000.0, 1100.0],
        },
        index=index,
    )
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    adapter = YFinanceAdapter(reference_bounds={"TMGH.CA": (1.0, 100.0)})
    candles = adapter.get_candles(
        "TMGH.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 3, tzinfo=UTC),
    )

    assert len(candles) == 2
    assert candles[0].close == pytest.approx(51.0)
    assert candles[0].open == pytest.approx(50.0)
    assert candles[0].high == pytest.approx(52.0)
    assert candles[0].low == pytest.approx(49.0)


def test_yfinance_adapter_passes_normal_egp_through(monkeypatch):
    index = pd.DatetimeIndex(["2026-12-01"])
    frame = pd.DataFrame(
        {
            "Open": [52.0],
            "High": [53.5],
            "Low": [51.5],
            "Close": [53.0],
            "Volume": [125000.0],
        },
        index=index,
    )
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    adapter = YFinanceAdapter(reference_bounds={"TMGH.CA": (1.0, 100.0)})
    candles = adapter.get_candles(
        "TMGH.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 2, tzinfo=UTC),
    )

    assert len(candles) == 1
    assert candles[0].close == pytest.approx(53.0)
    assert candles[0].open == pytest.approx(52.0)


def test_yfinance_adapter_handles_multiindex_columns(monkeypatch):
    index = pd.DatetimeIndex(["2026-12-01", "2026-12-02"])
    columns = pd.MultiIndex.from_tuples(
        [
            ("Open", "TMGH.CA"),
            ("High", "TMGH.CA"),
            ("Low", "TMGH.CA"),
            ("Close", "TMGH.CA"),
            ("Volume", "TMGH.CA"),
        ]
    )
    frame = pd.DataFrame(
        [
            [5000.0, 5200.0, 4900.0, 5100.0, 1000.0],
            [5100.0, 5300.0, 5000.0, 5200.0, 1100.0],
        ],
        index=index,
        columns=columns,
    )
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    adapter = YFinanceAdapter(reference_bounds={"TMGH.CA": (1.0, 100.0)})
    candles = adapter.get_candles(
        "TMGH.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 3, tzinfo=UTC),
    )

    assert len(candles) == 2
    assert candles[0].close == pytest.approx(51.0)
    assert candles[1].high == pytest.approx(53.0)
    assert candles[0].ticker == "TMGH.CA"
    assert candles[0].timeframe == "1d"


class StubMarketDataProvider:
    def __init__(self, candles=None, error=None):
        self.candles = candles
        self.error = error

    def get_candles(self, ticker, timeframe, start, end):
        if self.error is not None:
            raise self.error
        return self.candles if self.candles is not None else []


def make_fallback_candle(ticker="CRST.CA"):
    return Candle(
        ticker=ticker,
        timestamp=datetime(2026, 12, 4, tzinfo=UTC),
        timeframe="1d",
        open=10.0,
        high=11.0,
        low=9.5,
        close=10.5,
        volume=123456.0,
    )


class FakeTradingViewAnalysis:
    time = datetime(2026, 12, 3, tzinfo=UTC)
    indicators = {
        "open": 10.0,
        "high": 11.0,
        "low": 9.5,
        "close": 10.5,
        "volume": 123456.0,
    }


class FakeTradingViewHandler:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def get_analysis(self):
        return FakeTradingViewAnalysis()


def test_composite_provider_falls_back_when_primary_returns_empty(monkeypatch):
    monkeypatch.setattr(
        "src.adapters.data.tradingview_adapter.TA_Handler",
        FakeTradingViewHandler,
    )
    primary = StubMarketDataProvider(candles=[])
    fallback = TradingViewAdapter()
    composite = CompositeMarketDataProvider(primary, fallback)

    candles = composite.get_candles(
        "CRST.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert len(candles) == 1
    assert candles[0].ticker == "CRST.CA"
    assert candles[0].close == pytest.approx(10.5)


def test_composite_provider_falls_back_when_primary_raises(monkeypatch):
    monkeypatch.setattr(
        "src.adapters.data.tradingview_adapter.TA_Handler",
        FakeTradingViewHandler,
    )
    primary = StubMarketDataProvider(error=RuntimeError("Yahoo unavailable"))
    fallback = TradingViewAdapter()
    composite = CompositeMarketDataProvider(primary, fallback)

    candles = composite.get_candles(
        "CRST.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert len(candles) == 1
    assert candles[0].ticker == "CRST.CA"
    assert candles[0].close == pytest.approx(10.5)


def test_crst_piastre_close_normalizes_to_one_point_zero_four(monkeypatch):
    index = pd.DatetimeIndex(["2026-12-03"])
    frame = pd.DataFrame(
        {
            "Open": [104.0],
            "High": [106.0],
            "Low": [102.0],
            "Close": [104.0],
            "Volume": [50000.0],
        },
        index=index,
    )
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    adapter = YFinanceAdapter()
    candles = adapter.get_candles(
        "CRST.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert len(candles) == 1
    assert candles[0].open == pytest.approx(1.04)
    assert candles[0].close == pytest.approx(1.04)


def test_yfinance_skips_nan_and_infinity_rows(monkeypatch, caplog):
    index = pd.DatetimeIndex(["2026-12-02", "2026-12-03", "2026-12-04"])
    frame = pd.DataFrame(
        {
            "Open": [float("nan"), 20.0, 21.0],
            "High": [21.0, float("inf"), 22.0],
            "Low": [19.0, 19.5, 20.5],
            "Close": [20.0, 20.5, 21.5],
            "Volume": [100.0, 100.0, 100.0],
        },
        index=index,
    )
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    candles = YFinanceAdapter().get_candles(
        "TMGH.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 5, tzinfo=UTC),
    )

    assert len(candles) == 1
    assert "Skipping invalid" in caplog.text


def test_yfinance_timestamps_are_africa_cairo(monkeypatch):
    index = pd.DatetimeIndex(["2026-12-03"])
    frame = pd.DataFrame(
        {
            "Open": [85.0],
            "High": [88.0],
            "Low": [84.0],
            "Close": [87.0],
            "Volume": [1000.0],
        },
        index=index,
    )
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    candles = YFinanceAdapter().get_candles(
        "TMGH.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert len(candles) == 1
    assert candles[0].timestamp.tzinfo is not None
    assert candles[0].timestamp.tzinfo == ZoneInfo("Africa/Cairo")


def test_yfinance_multiindex_multiple_tickers_matches_requested(monkeypatch):
    index = pd.DatetimeIndex(["2026-12-03"])
    columns = pd.MultiIndex.from_tuples(
        [
            ("Open", "TMGH.CA"),
            ("High", "TMGH.CA"),
            ("Low", "TMGH.CA"),
            ("Close", "TMGH.CA"),
            ("Volume", "TMGH.CA"),
            ("Open", "BIOC.CA"),
            ("High", "BIOC.CA"),
            ("Low", "BIOC.CA"),
            ("Close", "BIOC.CA"),
            ("Volume", "BIOC.CA"),
        ]
    )
    frame = pd.DataFrame(
        [[85.0, 88.0, 84.0, 87.0, 1000.0,
          380.0, 381.0, 362.0, 367.0, 191685.0]],
        index=index,
        columns=columns,
    )
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    adapter = YFinanceAdapter()
    tmgh_candles = adapter.get_candles(
        "TMGH.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )
    bioc_candles = adapter.get_candles(
        "BIOC.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert tmgh_candles[0].close == pytest.approx(87.0)
    assert bioc_candles[0].close == pytest.approx(367.0)


def _bioc_three_year_frame() -> pd.DataFrame:
    historical = [35.0 + index / 3.0 for index in range(31)]
    closes = historical + [250.0, 300.0, 340.0, 360.0, 367.0]
    return pd.DataFrame(
        {
            "Open": [close - 0.5 for close in closes],
            "High": [close + 1.0 for close in closes],
            "Low": [close - 1.0 for close in closes],
            "Close": closes,
            "Volume": [100000.0] * len(closes),
        },
        index=pd.date_range("2023-12-01", periods=len(closes), freq="MS"),
    )


def test_yfinance_historical_rally_uses_latest_five_for_bounds(monkeypatch):
    frame = _bioc_three_year_frame()
    assert float(frame["Close"].median()) < 80.0
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    candles = YFinanceAdapter().get_candles(
        "BIOC.CA",
        "1d",
        datetime(2023, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 1, tzinfo=UTC),
    )

    assert len(candles) == 36
    assert candles[0].close == pytest.approx(35.0)
    assert candles[-1].close == pytest.approx(367.0)


def test_yfinance_corrects_individual_100x_spike_in_multi_year_series(monkeypatch):
    frame = _bioc_three_year_frame()
    frame.iloc[-3, frame.columns.get_loc("Close")] = 34000.0
    frame.iloc[-3, frame.columns.get_loc("Open")] = 33999.5
    frame.iloc[-3, frame.columns.get_loc("High")] = 34001.0
    frame.iloc[-3, frame.columns.get_loc("Low")] = 33999.0
    monkeypatch.setattr(
        "src.adapters.data.yfinance_adapter.yf.download",
        lambda *args, **kwargs: frame,
    )

    candles = YFinanceAdapter().get_candles(
        "BIOC.CA",
        "1d",
        datetime(2023, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 1, tzinfo=UTC),
    )

    assert len(candles) == 36
    assert candles[-3].close == pytest.approx(340.0)
    assert candles[-3].open == pytest.approx(339.995)


class FakePiastreTradingViewHandler:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def get_analysis(self):
        analysis = FakeTradingViewAnalysis()
        analysis.indicators = {
            "open": 104.0,
            "high": 106.0,
            "low": 102.0,
            "close": 104.0,
            "volume": 50000.0,
        }
        analysis.time = datetime(2026, 12, 3, tzinfo=UTC)
        return analysis


def test_tradingview_normalizes_piastre(monkeypatch):
    monkeypatch.setattr(
        "src.adapters.data.tradingview_adapter.TA_Handler",
        FakePiastreTradingViewHandler,
    )
    adapter = TradingViewAdapter()
    candles = adapter.get_candles(
        "CRST.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert len(candles) == 1
    assert candles[0].close == pytest.approx(1.04)
    assert candles[0].timestamp.tzinfo == ZoneInfo("Africa/Cairo")


def test_tradingview_naive_analysis_time_matches_end_without_shift(monkeypatch):
    class NaiveTimeHandler:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def get_analysis(self):
            analysis = FakeTradingViewAnalysis()
            analysis.indicators = {
                "open": 104.0,
                "high": 106.0,
                "low": 102.0,
                "close": 104.0,
                "volume": 50000.0,
            }
            analysis.time = datetime(2026, 12, 3, 15, 6)
            return analysis

    monkeypatch.setattr(
        "src.adapters.data.tradingview_adapter.TA_Handler",
        NaiveTimeHandler,
    )

    cairo = ZoneInfo("Africa/Cairo")
    start = datetime(2026, 12, 3, 15, 0, tzinfo=cairo)
    end = datetime(2026, 12, 3, 15, 6, tzinfo=cairo)
    candles = TradingViewAdapter().get_candles("CRST.CA", "1d", start, end)

    assert len(candles) == 1
    assert candles[0].timestamp == end
    assert candles[0].timestamp.hour == 15
    assert candles[0].timestamp.tzinfo == cairo


def test_tradingview_rejects_out_of_range_timestamp(monkeypatch, caplog):
    monkeypatch.setattr(
        "src.adapters.data.tradingview_adapter.TA_Handler",
        FakePiastreTradingViewHandler,
    )
    adapter = TradingViewAdapter()
    candles = adapter.get_candles(
        "CRST.CA",
        "1d",
        datetime(2026, 11, 1, tzinfo=UTC),
        datetime(2026, 11, 30, tzinfo=UTC),
    )

    assert candles == []
    assert "outside requested range" in caplog.text


def test_tradingview_unsupported_timeframe_raises():
    with pytest.raises(ValueError, match="supports only 1d and 1h"):
        TradingViewAdapter().get_candles(
            "CRST.CA",
            "4h",
            datetime(2026, 12, 1, tzinfo=UTC),
            datetime(2026, 12, 4, tzinfo=UTC),
        )


def test_tradingview_logs_handler_exception(monkeypatch, caplog):
    class BrokenHandler:
        def __init__(self, **kwargs):
            pass

        def get_analysis(self):
            raise RuntimeError("TradingView unavailable")

    monkeypatch.setattr(
        "src.adapters.data.tradingview_adapter.TA_Handler",
        BrokenHandler,
    )

    candles = TradingViewAdapter(timeout=1.0).get_candles(
        "CRST.CA",
        "1d",
        datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 12, 4, tzinfo=UTC),
    )

    assert candles == []
    assert "TradingView market-data request failed" in caplog.text
