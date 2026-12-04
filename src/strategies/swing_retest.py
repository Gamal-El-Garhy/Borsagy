from collections.abc import Sequence

from ..domain.models import Candle, SignalDirection, TechnicalSignal
from ..domain.ports import ISignalStrategy


class SwingRetestStrategy(ISignalStrategy):
    def __init__(
        self,
        lookback: int = 2,
        tolerance: float = 0.01,
    ) -> None:
        self.lookback = lookback
        self.tolerance = tolerance

    def get_pivots(
        self,
        candles: Sequence[Candle],
    ) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
        pivot_highs: list[tuple[int, float]] = []
        pivot_lows: list[tuple[int, float]] = []
        for index in range(self.lookback, len(candles) - self.lookback):
            window = candles[index - self.lookback:index + self.lookback + 1]
            if candles[index].high == max(candle.high for candle in window):
                pivot_highs.append((index, candles[index].high))
            if candles[index].low == min(candle.low for candle in window):
                pivot_lows.append((index, candles[index].low))
        return pivot_highs, pivot_lows

    def get_trading_range(
        self,
        candles: Sequence[Candle],
    ) -> tuple[float, float, float] | None:
        pivot_highs, pivot_lows = self.get_pivots(candles)
        if not pivot_highs or not pivot_lows:
            return None
        support = pivot_lows[-1][1]
        resistance = pivot_highs[-1][1]
        if resistance <= support:
            return None
        latest = candles[-1].close
        position = (latest - support) / (resistance - support)
        return support, resistance, position

    def evaluate(self, context: object) -> TechnicalSignal:
        if not isinstance(context, Sequence) or isinstance(context, (str, bytes)):
            raise TypeError("SwingRetestStrategy requires a sequence of Candle values")
        candles = list(context)
        if not candles or not all(isinstance(candle, Candle) for candle in candles):
            raise TypeError("SwingRetestStrategy requires Candle values")
        ticker = candles[-1].ticker
        if len(candles) < (2 * self.lookback) + 4:
            return TechnicalSignal(ticker, SignalDirection.HOLD, 0.0, "Insufficient data")

        pivot_highs: list[tuple[int, float]] = []
        pivot_lows: list[tuple[int, float]] = []
        for index in range(self.lookback, len(candles) - self.lookback):
            window = candles[index - self.lookback:index + self.lookback + 1]
            if candles[index].high == max(candle.high for candle in window):
                pivot_highs.append((index, candles[index].high))
            if candles[index].low == min(candle.low for candle in window):
                pivot_lows.append((index, candles[index].low))

        if not pivot_highs or not pivot_lows:
            return TechnicalSignal(ticker, SignalDirection.HOLD, 0.0, "No pivots")

        resistance_index, resistance = pivot_highs[-1]
        _, support = pivot_lows[-1]
        latest = candles[-1]
        latest_index = len(candles) - 1
        range_width = resistance - support
        if range_width <= 0:
            return TechnicalSignal(ticker, SignalDirection.HOLD, 0.0, "Invalid range")

        breakout_index: int | None = None
        breakout_candle: Candle | None = None
        for index in range(resistance_index + 1, latest_index):
            if candles[index].close > resistance:
                breakout_index = index
                breakout_candle = candles[index]
                break

        breakout_seen = (
            breakout_index is not None
            and breakout_candle is not None
            and latest_index >= breakout_index + 2
        )
        low_distance = abs(latest.low - resistance) / resistance
        close_distance = abs(latest.close - resistance) / resistance
        within_symmetric_zone = (
            resistance * (1.0 - self.tolerance)
            <= latest.low
            <= resistance * (1.0 + self.tolerance)
        )
        near_retest = (
            low_distance <= self.tolerance
            or close_distance <= self.tolerance
            or within_symmetric_zone
        )
        holds_support = latest.close >= support
        lower_pullback_volume = (
            breakout_seen
            and breakout_candle is not None
            and latest.volume < breakout_candle.volume
        )

        if breakout_seen and near_retest and holds_support and lower_pullback_volume:
            position = (latest.close - support) / range_width
            return TechnicalSignal(
                ticker,
                SignalDirection.BUY,
                0.72,
                f"Resistance breakout retest confirmed; range position={position:.2f}",
            )
        return TechnicalSignal(ticker, SignalDirection.HOLD, 0.0, "No valid breakout retest")
