from collections.abc import Sequence
from math import inf, isfinite, sqrt

from ..domain.models import (
    BacktestReport,
    BacktestTrade,
    Candle,
    SignalDirection,
)
from ..domain.ports import ISignalStrategy


class BacktestEngine:
    def __init__(
        self,
        strategy: ISignalStrategy,
        target_pct: float = 0.02,
        stop_pct: float = 0.02,
        fee_per_leg: float = 0.00175,
        quantity: float = 1.0,
        risk_free_rate: float = 0.0,
    ) -> None:
        if (
            target_pct <= 0
            or stop_pct <= 0
            or fee_per_leg < 0
            or quantity <= 0
            or not isfinite(risk_free_rate)
        ):
            raise ValueError(
                "Targets, stops, and quantity must be positive; fees non-negative "
                "and risk_free_rate finite"
            )
        self.strategy = strategy
        self.target_pct = target_pct
        self.stop_pct = stop_pct
        self.fee_per_leg = fee_per_leg
        self.quantity = quantity
        self.risk_free_rate = risk_free_rate

    def run(self, candles: Sequence[Candle]) -> BacktestReport:
        trades: list[BacktestTrade] = []
        index = 0

        while index < len(candles) - 1:
            visible_candles = candles[:index + 1]
            signal = self.strategy.evaluate(visible_candles)
            if signal.direction != SignalDirection.BUY:
                index += 1
                continue

            entry_index = index + 1
            entry_candle = candles[entry_index]
            entry_price = entry_candle.open
            if entry_price <= 0:
                index += 1
                continue

            target_price = entry_price * (1.0 + self.target_pct)
            stop_price = entry_price * (1.0 - self.stop_pct)
            exit_index = len(candles) - 1
            exit_price = candles[exit_index].close
            exit_reason = "END_OF_DATA"

            for candidate_index in range(entry_index, len(candles)):
                candidate = candles[candidate_index]
                stop_hit = candidate.low <= stop_price
                target_hit = candidate.high >= target_price
                if stop_hit:
                    exit_index = candidate_index
                    exit_price = stop_price
                    exit_reason = "STOP_LOSS"
                    break
                if target_hit:
                    exit_index = candidate_index
                    exit_price = target_price
                    exit_reason = "TARGET"
                    break

            entry_cost = entry_price * (1.0 + self.fee_per_leg)
            exit_proceeds = exit_price * (1.0 - self.fee_per_leg)
            net_pnl = (exit_proceeds - entry_cost) * self.quantity
            net_return_pct = net_pnl / (entry_cost * self.quantity) * 100.0
            trades.append(
                BacktestTrade(
                    ticker=entry_candle.ticker,
                    entry_timestamp=entry_candle.timestamp,
                    exit_timestamp=candles[exit_index].timestamp,
                    entry_price=entry_price,
                    exit_price=exit_price,
                    quantity=self.quantity,
                    net_pnl_egp=net_pnl,
                    net_return_pct=net_return_pct,
                    exit_reason=exit_reason,
                )
            )
            index = exit_index + 1

        returns = [trade.net_return_pct for trade in trades]
        wins = [trade for trade in trades if trade.net_pnl_egp > 0]
        losses = [trade for trade in trades if trade.net_pnl_egp < 0]
        equity = 1.0
        equity_curve = [equity]
        peak = 1.0
        max_drawdown = 0.0
        for return_pct in returns:
            equity *= 1.0 + return_pct / 100.0
            equity_curve.append(equity)
            peak = max(peak, equity)
            if peak:
                max_drawdown = max(max_drawdown, (peak - equity) / peak * 100.0)

        sharpe_ratio = 0.0
        if len(returns) > 1:
            span_seconds = (
                trades[-1].exit_timestamp - trades[0].entry_timestamp
            ).total_seconds()
            span_years = span_seconds / (365.25 * 24.0 * 60.0 * 60.0)
            trades_per_year = len(returns) / span_years if span_years > 0 else 0.0
            risk_free_per_trade_pct = (
                self.risk_free_rate * 100.0 / trades_per_year
                if trades_per_year > 0
                else 0.0
            )
            excess_returns = [
                value - risk_free_per_trade_pct for value in returns
            ]
            mean_return = sum(excess_returns) / len(excess_returns)
            variance = sum((value - mean_return) ** 2 for value in excess_returns) / (
                len(excess_returns) - 1
            )
            if variance > 0:
                sharpe_ratio = mean_return / sqrt(variance) * sqrt(trades_per_year)

        gross_wins = sum(trade.net_pnl_egp for trade in wins)
        gross_losses = abs(sum(trade.net_pnl_egp for trade in losses))
        profit_factor = gross_wins / gross_losses if gross_losses else (inf if wins else 0.0)

        return BacktestReport(
            total_trades=len(trades),
            win_rate=len(wins) / len(trades) * 100.0 if trades else 0.0,
            total_net_return_pct=(equity_curve[-1] - 1.0) * 100.0,
            max_drawdown_pct=max_drawdown,
            sharpe_ratio=sharpe_ratio,
            profit_factor=profit_factor,
            trades=trades,
        )
