import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from ..domain.models import Candle, SignalDirection, TechnicalSignal
from ..domain.ports import ISignalStrategy


class StrategyEngine(ISignalStrategy):
    def __init__(
        self,
        strategies: Sequence[ISignalStrategy] | None = None,
        weights_path: Path | None = None,
    ) -> None:
        self.strategies = list(strategies or [])
        self.weights = self._load_weights(
            weights_path or Path("config/private_alpha")
        )

    def _load_weights(self, weights_path: Path) -> dict[str, float]:
        defaults = {
            "lookback": 2.0,
            "breakout_tolerance": 0.01,
            "higher_close_count": 3.0,
            "volume_ratio": 1.2,
        }
        if not weights_path.exists():
            return defaults
        for weight_file in sorted(weights_path.glob("*.json")):
            try:
                loaded = json.loads(weight_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    defaults.update(
                        {
                            str(key): float(value)
                            for key, value in loaded.items()
                            if isinstance(value, (int, float))
                        }
                    )
            except (OSError, json.JSONDecodeError, ValueError):
                continue
        return defaults

    def evaluate(self, context: Any) -> TechnicalSignal:
        candles = cast(Sequence[Candle], context)
        signals = [strategy.evaluate(candles) for strategy in self.strategies]
        if not signals:
            ticker = candles[-1].ticker if candles else ""
            return TechnicalSignal(ticker, SignalDirection.HOLD, 0.0, "No strategies registered")

        buy_signals = [signal for signal in signals if signal.direction == SignalDirection.BUY]
        if buy_signals:
            best = max(buy_signals, key=lambda signal: signal.confidence)
            return best
        sell_signals = [signal for signal in signals if signal.direction == SignalDirection.SELL]
        if sell_signals:
            best = max(sell_signals, key=lambda signal: signal.confidence)
            return best
        ticker = candles[-1].ticker if candles else ""
        return TechnicalSignal(ticker, SignalDirection.HOLD, 0.0, "No strategy confirmed")
