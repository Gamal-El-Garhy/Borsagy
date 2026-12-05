from collections.abc import Sequence

from ..domain.models import (
    Candle,
    GeopoliticalAlert,
    PositionAdvice,
    SettlementType,
    ShariahStatus,
    StockMeta,
)
from ..strategies.swing_retest import SwingRetestStrategy


class PositionAdvisor:
    def __init__(
        self,
        fee_rate_round_trip: float = 0.0035,
        settlement_types: dict[str, SettlementType] | None = None,
        trailing_stop_pct: float = 0.05,
    ) -> None:
        if not 0.0 <= trailing_stop_pct < 1.0:
            raise ValueError("trailing_stop_pct must be between 0 and 1")
        self.fee_rate_round_trip = fee_rate_round_trip
        self.settlement_types = settlement_types or {}
        self.trailing_stop_pct = trailing_stop_pct

    def advise(
        self,
        ticker: str,
        entry_price: float,
        candles: Sequence[Candle],
        stock_meta: StockMeta,
        geopolitical_alert: GeopoliticalAlert | None = None,
    ) -> PositionAdvice:
        if entry_price <= 0:
            raise ValueError("entry_price must be positive")
        if not candles:
            raise ValueError("candles must not be empty")
        if any(candle.ticker != ticker for candle in candles):
            raise ValueError("all candles must belong to ticker")

        current_price = candles[-1].close
        gross_pnl_pct = (current_price - entry_price) / entry_price * 100.0
        net_current = current_price * (1.0 - self.fee_rate_round_trip / 2.0)
        net_entry = entry_price * (1.0 + self.fee_rate_round_trip / 2.0)
        net_pnl_pct = (net_current - net_entry) / net_entry * 100.0

        pivot_highs, pivot_lows = SwingRetestStrategy(lookback=2).get_pivots(candles)
        support_levels = [price for _, price in pivot_lows if price < current_price]
        resistance_levels = [price for _, price in pivot_highs if price > current_price]
        latest_swing_support = next(
            (price for _, price in reversed(pivot_lows) if price < current_price),
            None,
        )
        latest_swing_pivot = pivot_lows[-1][1] if pivot_lows else None
        support = max(support_levels) if support_levels else latest_swing_support
        resistance = min(resistance_levels) if resistance_levels else None
        trailing_stop = (
            max(support, current_price * (1.0 - self.trailing_stop_pct))
            if support is not None and support < current_price
            else current_price * (1.0 - self.trailing_stop_pct)
        )

        if latest_swing_pivot is not None and current_price < latest_swing_pivot:
            action_code = "CAUTION_SUPPORT_BREAK"
        elif resistance is not None and current_price >= resistance * 0.98:
            action_code = "TAKE_PROFIT_ZONE"
        else:
            action_code = "HOLD_TRAILING_STOP"

        banners: list[str] = []
        if (
            geopolitical_alert is not None
            and geopolitical_alert.high_risk
            and geopolitical_alert.ticker == ticker
        ):
            banners.append("RED: GEOPOLITICAL HIGH RISK")

        return PositionAdvice(
            ticker=ticker,
            action_code=action_code,
            gross_pnl_pct=gross_pnl_pct,
            net_pnl_pct=net_pnl_pct,
            nearest_support=support,
            nearest_resistance=resistance,
            suggested_trailing_stop=trailing_stop,
            next_resistance_target=resistance,
            shariah_status=stock_meta.shariah_status
            if stock_meta.ticker == ticker
            else ShariahStatus.NON_EGX33_UNVERIFIED,
            settlement_type=self.settlement_types.get(ticker, SettlementType.T2),
            warning_banners=banners,
        )
