import logging
from collections.abc import Sequence
from datetime import datetime

from ...domain.models import Candle
from ...domain.ports import IMarketDataProvider


class CompositeMarketDataProvider(IMarketDataProvider):
    """Try Yahoo Finance first and fall back to TradingView."""

    def __init__(
        self,
        primary_provider: IMarketDataProvider,
        fallback_provider: IMarketDataProvider,
    ) -> None:
        self.primary_provider = primary_provider
        self.fallback_provider = fallback_provider
        self.logger = logging.getLogger(__name__)

    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> Sequence[Candle]:
        try:
            candles = self.primary_provider.get_candles(
                ticker,
                timeframe,
                start,
                end,
            )
            if candles:
                return candles
            self.logger.warning(
                "Primary market-data provider returned no candles",
                extra={"ticker": ticker, "timeframe": timeframe},
            )
        except Exception as exc:
            self.logger.warning(
                "Primary market-data provider failed",
                extra={
                    "ticker": ticker,
                    "timeframe": timeframe,
                    "error": str(exc),
                },
            )

        try:
            return list(
                self.fallback_provider.get_candles(
                    ticker,
                    timeframe,
                    start,
                    end,
                )
            )
        except Exception as exc:
            self.logger.warning(
                "Fallback market-data provider failed",
                extra={
                    "ticker": ticker,
                    "timeframe": timeframe,
                    "error": str(exc),
                },
            )
            return []
