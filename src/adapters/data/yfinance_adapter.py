import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from statistics import median
from typing import cast
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from ...domain.models import Candle
from ...domain.ports import IMarketDataProvider
from ...domain.watchlist import STARTER_STOCKS


class YFinanceAdapter(IMarketDataProvider):
    """Fetch confirmed yfinance candles and normalize them to EGP."""

    def __init__(
        self,
        reference_bounds: Mapping[str, tuple[float, float]] | None = None,
    ) -> None:
        self.reference_bounds = dict(reference_bounds or {})
        if not reference_bounds:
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
            raise ValueError("YFinanceAdapter supports only 1d and 1h candles")

        frame = yf.download(
            ticker,
            start=start,
            end=end,
            interval=timeframe,
            auto_adjust=False,
            progress=False,
        )
        if frame is None or frame.empty:
            return []

        try:
            normalized_frame = self._normalize_frame(ticker, frame)
        except ValueError as exc:
            logging.warning("Skipping %s candles: %s", ticker, exc)
            return []
        candles: list[Candle] = []

        for index, row in normalized_frame.iterrows():
            timestamp = self._to_datetime(index)
            try:
                close = self._finite_float(row, "Close")
                candle_values = (
                    self._finite_float(row, "Open"),
                    self._finite_float(row, "High"),
                    self._finite_float(row, "Low"),
                    close,
                    self._finite_float(row, "Volume"),
                )
            except (KeyError, ValueError) as exc:
                logging.warning("Skipping invalid %s candle at %s: %s", ticker, timestamp, exc)
                continue

            candles.append(Candle(
                ticker=ticker,
                timestamp=timestamp,
                timeframe=timeframe,
                open=candle_values[0],
                high=candle_values[1],
                low=candle_values[2],
                close=candle_values[3],
                volume=candle_values[4],
            ))

        return candles

    def _normalize_frame(self, ticker: str, frame: pd.DataFrame) -> pd.DataFrame:
        result = frame.copy()

        if isinstance(result.columns, pd.MultiIndex):
            flattened = pd.DataFrame(index=result.index)
            matching_ticker = False

            for column in ("Open", "High", "Low", "Close", "Volume"):
                if (column, ticker) in result.columns:
                    flattened[column] = result[(column, ticker)].astype(float)
                    matching_ticker = True
                elif (ticker, column) in result.columns:
                    flattened[column] = result[(ticker, column)].astype(float)
                    matching_ticker = True

            if matching_ticker:
                result = flattened
            else:
                raise ValueError(
                    f"yfinance MultiIndex response has no columns for exact ticker {ticker}"
                )
        else:
            result.columns = [str(column) for column in result.columns]

        if "Close" not in result.columns:
            raise ValueError(f"yfinance response for {ticker} has no Close column")

        closes = [float(value) for value in result["Close"].tolist()]
        scale = self._detect_scale(ticker, closes)
        if scale == 1.0:
            return result

        for column in ("Open", "High", "Low", "Close"):
            if column in result.columns:
                result[column] = result[column].astype(float) * scale
        return result

    def _detect_scale(self, ticker: str, closes: Sequence[float]) -> float:
        finite_closes = [
            value for value in closes
            if value is not None and float(value) == float(value) and float(value) != float("inf")
        ]
        if not finite_closes:
            raise ValueError(f"yfinance response for {ticker} has no usable Close values")

        reference = self.reference_bounds.get(ticker)
        if reference is not None:
            lower, upper = reference
        else:
            lower, upper = 0.1, 10000.0

        typical = float(median([float(value) for value in finite_closes]))

        if lower <= typical <= upper:
            return 1.0
        if upper < typical <= upper * 1.10:
            return 1.0
        if lower <= typical / 100.0 <= upper:
            return 0.01
        if lower <= typical * 100.0 <= upper:
            return 100.0

        raise ValueError(
            f"{ticker} Close median {typical:.6g} is outside EGP reference bounds "
            f"{lower:.6g}-{upper:.6g}, even after 100x correction"
        )

    @staticmethod
    def _to_datetime(index: object) -> datetime:
        timestamp = cast(datetime, pd.Timestamp(index).to_pydatetime())
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        return timestamp.astimezone(ZoneInfo("Africa/Cairo"))

    @staticmethod
    def _finite_float(row: pd.Series, column: str) -> float:
        value = float(row[column])
        if value != value or value == float("inf") or value == float("-inf"):
            raise ValueError(f"yfinance response contains invalid {column}")
        return value
