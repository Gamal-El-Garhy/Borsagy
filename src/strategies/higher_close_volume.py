from collections.abc import Sequence

from ..domain.models import Candle, SignalDirection, TechnicalSignal
from ..domain.ports import ISignalStrategy


class HigherCloseVolumeStrategy(ISignalStrategy):
    def __init__(
        self,
        k: int = 3,
        volume_ratio: float = 1.2,
        average_candles: int = 20,
    ) -> None:
        self.k = k
        self.volume_ratio = volume_ratio
        self.average_candles = average_candles

    def evaluate(self, context: object) -> TechnicalSignal:
        if not isinstance(context, Sequence) or isinstance(context, (str, bytes)):
            raise TypeError("HigherCloseVolumeStrategy requires a sequence of Candle values")
        candles = list(context)
        if not candles or not all(isinstance(candle, Candle) for candle in candles):
            raise TypeError("HigherCloseVolumeStrategy requires Candle values")
        if len(candles) < self.k + 1:
            return TechnicalSignal(
                candles[-1].ticker,
                SignalDirection.HOLD,
                0.0,
                "Insufficient data",
            )

        latest = candles[-1]
        recent = candles[-self.k:]
        if not all(
            recent[index].close > recent[index - 1].close
            for index in range(1, len(recent))
        ):
            return TechnicalSignal(
                latest.ticker,
                SignalDirection.HOLD,
                0.0,
                "No higher-close sequence",
            )

        average_window = candles[
            max(0, len(candles) - self.average_candles - 1):-1
        ]
        average_volume = sum(candle.volume for candle in average_window) / len(average_window)
        rising_volume = latest.volume >= candles[-2].volume
        confirmed_volume = latest.volume >= average_volume * self.volume_ratio
        if not rising_volume or not confirmed_volume:
            return TechnicalSignal(latest.ticker, SignalDirection.HOLD, 0.0, "Volume not confirmed")

        candle_range = latest.high - latest.low
        if candle_range <= 0:
            return TechnicalSignal(latest.ticker, SignalDirection.HOLD, 0.0, "Invalid candle range")
        upper_wick = latest.high - latest.close
        close_position = (latest.close - latest.low) / candle_range
        body = abs(latest.close - latest.open)
        fakeout = upper_wick > body * 0.5 and close_position < 2 / 3
        if fakeout:
            return TechnicalSignal(latest.ticker, SignalDirection.HOLD, 0.0, "Upper-wick bull trap")
        if close_position < 2 / 3:
            return TechnicalSignal(
                latest.ticker,
                SignalDirection.HOLD,
                0.0,
                "Close not in upper third",
            )

        return TechnicalSignal(
            latest.ticker,
            SignalDirection.BUY,
            0.78,
            f"{self.k} higher closes confirmed by rising volume",
        )
