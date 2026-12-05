from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite

from ..domain.models import GeopoliticalAlert, PaperTrade, ShariahStatus, StockMeta
from ..domain.watchlist import get_stock_meta


@dataclass(frozen=True)
class PortfolioHolding:
    ticker: str
    quantity: float
    entry_price: float
    current_price: float
    market_value: float
    cost_basis: float
    net_pnl_egp: float
    net_pnl_pct: float
    sector: str
    shariah_status: ShariahStatus
    trade_id: int | None


@dataclass(frozen=True)
class PortfolioSummary:
    total_market_value: float
    cost_basis: float
    net_pnl_egp: float
    net_pnl_pct: float
    shariah_breakdown: dict[str, float]
    sector_allocation: dict[str, float]
    concentration_warnings: tuple[str, ...]
    holdings: tuple[PortfolioHolding, ...]


class PortfolioManager:
    def __init__(
        self,
        fee_rate_round_trip: float = 0.0035,
        concentration_limit: float = 0.30,
    ) -> None:
        if not 0 <= fee_rate_round_trip < 1:
            raise ValueError("fee_rate_round_trip must be between 0 and 1")
        if not 0 < concentration_limit < 1:
            raise ValueError("concentration_limit must be between 0 and 1")
        self.fee_rate_round_trip = fee_rate_round_trip
        self.concentration_limit = concentration_limit

    def summarize(
        self,
        holdings: Sequence[PaperTrade],
        current_prices: Mapping[str, float],
        geopolitical_alerts: Sequence[GeopoliticalAlert] = (),
    ) -> PortfolioSummary:
        open_trades = [trade for trade in holdings if trade.status == "OPEN"]
        high_risk_tickers = {
            alert.ticker for alert in geopolitical_alerts if alert.high_risk
        }
        half_fee = self.fee_rate_round_trip / 2.0
        holding_summaries: list[PortfolioHolding] = []
        stock_values: dict[str, float] = {}
        sector_values: dict[str, float] = {}
        shariah_values: dict[str, float] = {}
        total_market_value = 0.0
        total_cost_basis = 0.0
        total_net_pnl = 0.0
        warnings: list[str] = []

        for trade in open_trades:
            current_price = current_prices.get(trade.ticker)
            if current_price is None or not isfinite(current_price) or current_price <= 0:
                raise ValueError(f"Missing positive current price for {trade.ticker}")
            meta = self._stock_meta(trade.ticker)
            market_value = trade.quantity * current_price
            cost_basis = trade.quantity * trade.entry_price
            net_cost = cost_basis * (1.0 + half_fee)
            net_value = market_value * (1.0 - half_fee)
            net_pnl = net_value - net_cost
            net_pnl_pct = net_pnl / net_cost * 100.0 if net_cost else 0.0

            total_market_value += market_value
            total_cost_basis += cost_basis
            total_net_pnl += net_pnl
            stock_values[trade.ticker] = stock_values.get(trade.ticker, 0.0) + market_value
            sector_values[meta.sector] = sector_values.get(meta.sector, 0.0) + market_value
            shariah_key = meta.shariah_status.value
            shariah_values[shariah_key] = (
                shariah_values.get(shariah_key, 0.0) + market_value
            )
            holding_summaries.append(
                PortfolioHolding(
                    ticker=trade.ticker,
                    quantity=trade.quantity,
                    entry_price=trade.entry_price,
                    current_price=current_price,
                    market_value=market_value,
                    cost_basis=cost_basis,
                    net_pnl_egp=net_pnl,
                    net_pnl_pct=net_pnl_pct,
                    sector=meta.sector,
                    shariah_status=meta.shariah_status,
                    trade_id=trade.id,
                )
            )
            if trade.ticker in high_risk_tickers:
                warnings.append(f"RED: GEOPOLITICAL HIGH RISK for {trade.ticker}")

        if total_market_value > 0:
            for ticker, value in stock_values.items():
                if value / total_market_value > self.concentration_limit:
                    warnings.append(
                        f"Stock concentration above {self.concentration_limit:.0%}: {ticker}"
                    )
            for sector, value in sector_values.items():
                if value / total_market_value > self.concentration_limit:
                    warnings.append(
                        f"Sector concentration above {self.concentration_limit:.0%}: {sector}"
                    )

        return PortfolioSummary(
            total_market_value=total_market_value,
            cost_basis=total_cost_basis,
            net_pnl_egp=total_net_pnl,
            net_pnl_pct=(
                total_net_pnl / (total_cost_basis * (1.0 + half_fee)) * 100.0
                if total_cost_basis
                else 0.0
            ),
            shariah_breakdown=self._percentages(shariah_values, total_market_value),
            sector_allocation=self._percentages(sector_values, total_market_value),
            concentration_warnings=tuple(warnings),
            holdings=tuple(holding_summaries),
        )

    def close_trade(self, trade: PaperTrade, exit_price: float) -> PaperTrade:
        if trade.status != "OPEN":
            raise ValueError("Only OPEN paper trades can be closed")
        if not isfinite(exit_price) or exit_price <= 0:
            raise ValueError("exit_price must be positive and finite")
        half_fee = self.fee_rate_round_trip / 2.0
        entry_cost = trade.entry_price * trade.quantity * (1.0 + half_fee)
        exit_proceeds = exit_price * trade.quantity * (1.0 - half_fee)
        trade.status = "CLOSED"
        trade.exit_price = exit_price
        trade.net_pnl_egp = exit_proceeds - entry_cost
        trade.net_pnl_pct = (
            trade.net_pnl_egp / entry_cost * 100.0 if entry_cost else 0.0
        )
        return trade

    @staticmethod
    def _stock_meta(ticker: str) -> StockMeta:
        try:
            return get_stock_meta(ticker)
        except KeyError:
            return StockMeta(ticker, "Unknown", ShariahStatus.NON_EGX33_UNVERIFIED)

    @staticmethod
    def _percentages(values: dict[str, float], total: float) -> dict[str, float]:
        if total <= 0:
            return {}
        return {key: value / total * 100.0 for key, value in values.items()}
