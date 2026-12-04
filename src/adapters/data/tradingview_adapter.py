import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from tradingview_ta import Interval, TA_Handler

from ...domain.models import Candle
from ...domain.ports import IMarketDataProvider
from ...domain.watchlist import STARTER_STOCKS

CAIRO_TZ = ZoneInfo("Africa/Cairo")


class TradingViewAdapter(IMarketDataProvider):
    """Fallback market-data snapshot adapter for EGX tickers."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout
        self.reference_bounds = {
            stock.ticker: stock.reference_bounds
            for stock in STARTER_STOCKS
            if stock.reference_bounds is not None
        }

    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> Sequence[Candle]:
        if timeframe not in {"1d", "1h"}:
            raise ValueError("TradingViewAdapter supports only 1d and 1h candles")

        interval = {
            "1d": Interval.INTERVAL_1_DAY,
            "1h": Interval.INTERVAL_1_HOUR,
        }[timeframe]

        try:
            symbol = ticker.strip().removesuffix(".CA")
            handler = TA_Handler(
                symbol=symbol,
                screener="egypt",
                exchange="EGX",
                interval=interval,
                timeout=self.timeout,
            )
            analysis = handler.get_analysis()
            indicators = getattr(analysis, "indicators", None)
            if not isinstance(indicators, dict):
                logging.warning("TradingView returned no indicators for %s", ticker)
                return []

            required = ("open", "high", "low", "close", "volume")
            if any(indicators.get(name) is None for name in required):
                logging.warning("TradingView indicators incomplete for %s", ticker)
                return []

            try:
                values = {
                    name: float(indicators[name])
                    for name in required
                }
            except (TypeError, ValueError) as exc:
                logging.warning("TradingView indicators invalid for %s: %s", ticker, exc)
                return []

            if any(
                value != value or value in (float("inf"), float("-inf"))
                for value in values.values()
            ):
                logging.warning("TradingView indicators contain NaN or inf for %s", ticker)
                return []

            scale = self._detect_scale(ticker, values["close"])
            if scale is None:
                return []
            for name in ("open", "high", "low", "close"):
                values[name] *= scale

            timestamp = self._analysis_timestamp(getattr(analysis, "time", None), ticker)
            if timestamp is None:
                return []

            start_cairo = self._to_cairo(start)
            end_cairo = self._to_cairo(end)
            timestamp = timestamp.astimezone(CAIRO_TZ)
            if timeframe == "1d":
                in_range = start_cairo.date() <= timestamp.date() <= end_cairo.date()
            else:
                in_range = start_cairo <= timestamp <= end_cairo + timedelta(minutes=2)
            if not in_range:
                logging.warning(
                    "TradingView candle outside requested range for %s: "
                    "timestamp=%s start=%s end=%s",
                    ticker,
                    timestamp.isoformat(),
                    start_cairo.isoformat(),
                    end_cairo.isoformat(),
                )
                return []

            return [
                Candle(
                    ticker=ticker,
                    timestamp=timestamp,
                    timeframe=timeframe,
                    open=values["open"],
                    high=values["high"],
                    low=values["low"],
                    close=values["close"],
                    volume=values["volume"],
                )
            ]
        except Exception:
            logging.exception("TradingView market-data request failed for %s", ticker)
            return []

    def _detect_scale(self, ticker: str, close: float) -> float | None:
        bounds = self.reference_bounds.get(ticker)
        if bounds is None:
            bounds = (0.1, 10000.0)

        lower, upper = bounds
        typical = float(median([close]))
        if lower <= typical <= upper:
            return 1.0
        if upper < typical <= upper * 1.10:
            return 1.0
        if lower <= typical / 100.0 <= upper:
            return 0.01
        if lower <= typical * 100.0 <= upper:
            return 100.0

        logging.warning(
            "TradingView close for %s is outside EGP bounds %s-%s "
            "and cannot be 100x corrected: %s",
            ticker,
            lower,
            upper,
            typical,
        )
        return None

    @staticmethod
    def _to_cairo(value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=CAIRO_TZ)
        return value.astimezone(CAIRO_TZ)

    @staticmethod
    def _analysis_timestamp(raw: object, ticker: str) -> datetime | None:
        if raw is None:
            logging.warning("TradingView analysis has no timestamp for %s", ticker)
            return None

        try:
            if isinstance(raw, datetime):
                timestamp = raw
            elif isinstance(raw, (int, float)):
                timestamp = datetime.fromtimestamp(float(raw), tz=UTC)
            else:
                timestamp = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=CAIRO_TZ)
            return timestamp.astimezone(CAIRO_TZ)
        except (TypeError, ValueError, OverflowError) as exc:
            logging.warning("TradingView timestamp invalid for %s: %s", ticker, exc)
            return None
