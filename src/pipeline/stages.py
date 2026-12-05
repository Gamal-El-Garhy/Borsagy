from dataclasses import dataclass, field

from ..domain.models import (
    Candle,
    FinalDecision,
    GeopoliticalAlert,
    SettlementType,
    ShariahStatus,
    StockMeta,
    TechnicalSignal,
)
from ..domain.ports import IPipelineStage


@dataclass
class PipelineContext:
    candles: list[Candle]
    stock_meta: StockMeta
    technical_signal: TechnicalSignal
    geopolitical_alert: GeopoliticalAlert | None = None
    veto_reason: str | None = None
    settlement_type: SettlementType = SettlementType.T2
    warning_banners: list[str] = field(default_factory=list)
    warning: bool = False
    confidence: float = 0.0
    position_size_multiplier: float = 1.0
    target_price: float | None = None
    stop_loss: float | None = None
    gross_expected_pnl: float | None = None
    net_target_price: float | None = None
    net_stop_loss: float | None = None
    net_expected_pnl: float | None = None
    round_trip_fee_rate: float = 0.0035

    def to_final_decision(self) -> FinalDecision:
        return FinalDecision(
            ticker=self.stock_meta.ticker,
            direction=self.technical_signal.direction,
            confidence=self.confidence,
            position_size_multiplier=self.position_size_multiplier,
            shariah_status=self.stock_meta.shariah_status,
            settlement_type=self.settlement_type,
            warning_banners=list(self.warning_banners),
            veto_reason=self.veto_reason,
            warning=self.warning,
        )


class DataSanityStage(IPipelineStage):
    def process(self, context: PipelineContext) -> PipelineContext:
        if context.veto_reason:
            return context
        if not context.candles:
            context.veto_reason = "DATA_SANITY_FAILED: candles are empty"
            return context

        for candle in context.candles:
            if (
                candle.open <= 0
                or candle.high <= 0
                or candle.low <= 0
                or candle.close <= 0
                or candle.volume < 0
            ):
                context.veto_reason = "DATA_SANITY_FAILED: non-positive OHLCV data"
                return context

        latest = context.candles[-1]
        bounds = context.stock_meta.reference_bounds
        if bounds is not None:
            lower, upper = bounds
            if not lower <= latest.close <= upper:
                context.veto_reason = (
                    f"DATA_SANITY_FAILED: latest close {latest.close:.6g} "
                    f"outside {lower:.6g}-{upper:.6g}"
                )
        return context


class MarketRulesStage(IPipelineStage):
    def __init__(
        self,
        settlement_type: SettlementType = SettlementType.T2,
        settlement_types: dict[str, SettlementType] | None = None,
        near_zero_volume: float = 1.0,
        halt_threshold: float = 0.10,
    ) -> None:
        self.settlement_type = settlement_type
        self.settlement_types = settlement_types or {}
        self.near_zero_volume = near_zero_volume
        self.halt_threshold = halt_threshold

    def process(self, context: PipelineContext) -> PipelineContext:
        if context.veto_reason:
            return context
        latest = context.candles[-1]
        if latest.volume <= self.near_zero_volume:
            context.veto_reason = "MARKET_RULES_VETO: near-zero liquidity"
            return context

        if len(context.candles) >= 2:
            previous = context.candles[-2]
            if previous.close > 0:
                change = (latest.close - previous.close) / previous.close
                if abs(change) >= self.halt_threshold:
                    context.veto_reason = "MARKET_RULES_VETO: suspected trading halt"
                    return context

        context.settlement_type = self.settlement_types.get(
            context.stock_meta.ticker,
            self.settlement_type,
        )

        if len(context.candles) >= 2:
            previous = context.candles[-2]
            upper_limit = previous.close * 1.20
            lower_limit = previous.close * 0.80
            upper_proximity = abs(upper_limit - latest.close) / upper_limit
            lower_proximity = abs(lower_limit - latest.close) / lower_limit
            if upper_proximity <= 0.02 or lower_proximity <= 0.02:
                context.warning = True
                context.warning_banners.append("20_PERCENT_DAILY_LIMIT_PROXIMITY")
        return context


class ShariahBadgeStage(IPipelineStage):
    def process(self, context: PipelineContext) -> PipelineContext:
        if context.stock_meta.shariah_status not in (
            ShariahStatus.EGX33_VERIFIED,
            ShariahStatus.NON_EGX33_UNVERIFIED,
        ):
            context.stock_meta = StockMeta(
                context.stock_meta.ticker,
                context.stock_meta.sector,
                ShariahStatus.NON_EGX33_UNVERIFIED,
                context.stock_meta.reference_bounds,
                context.stock_meta.name_ar,
                context.stock_meta.name_en,
            )
        return context


class GeopoliticsRiskStage(IPipelineStage):
    def __init__(self, confidence_penalty: float = 0.25) -> None:
        self.confidence_penalty = confidence_penalty

    def process(self, context: PipelineContext) -> PipelineContext:
        if context.veto_reason:
            return context
        alert = context.geopolitical_alert
        matches_stock = alert is not None and alert.ticker == context.stock_meta.ticker
        if matches_stock and alert is not None and alert.high_risk:
            context.confidence *= 1.0 - self.confidence_penalty
            context.position_size_multiplier *= 0.5
            context.warning = True
            context.warning_banners.append("RED: GEOPOLITICAL HIGH RISK")
        return context


class EGXFeesStage(IPipelineStage):
    def __init__(
        self,
        round_trip_fee_rate: float = 0.0035,
        target_pct: float = 0.02,
        stop_pct: float = 0.02,
    ) -> None:
        self.round_trip_fee_rate = round_trip_fee_rate
        self.target_pct = target_pct
        self.stop_pct = stop_pct

    def process(self, context: PipelineContext) -> PipelineContext:
        if context.veto_reason or not context.candles:
            return context
        latest_close = context.candles[-1].close
        gross_target = context.target_price or latest_close * (1.0 + self.target_pct)
        gross_stop = context.stop_loss or latest_close * (1.0 - self.stop_pct)
        context.target_price = gross_target
        context.stop_loss = gross_stop
        context.round_trip_fee_rate = self.round_trip_fee_rate
        per_leg_fee = self.round_trip_fee_rate / 2.0
        context.net_target_price = gross_target * (1.0 - per_leg_fee)
        context.net_stop_loss = gross_stop * (1.0 - per_leg_fee)
        context.gross_expected_pnl = gross_target - gross_stop
        context.net_expected_pnl = context.gross_expected_pnl * (1.0 - per_leg_fee)
        return context
