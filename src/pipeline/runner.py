from collections.abc import Sequence

from ..domain.events import EventBus
from ..domain.models import (
    Candle,
    GeopoliticalAlert,
    StockMeta,
    TechnicalSignal,
)
from ..domain.ports import IPipelineStage
from .stages import (
    DataSanityStage,
    EGXFeesStage,
    GeopoliticsRiskStage,
    MarketRulesStage,
    PipelineContext,
    ShariahBadgeStage,
)


class PipelineRunner:
    def __init__(
        self,
        stages: Sequence[IPipelineStage] | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self.stages = list(
            stages
            or (
                DataSanityStage(),
                MarketRulesStage(),
                ShariahBadgeStage(),
                GeopoliticsRiskStage(),
                EGXFeesStage(),
            )
        )
        self.event_bus = event_bus or EventBus()

    def run(
        self,
        context: PipelineContext,
    ) -> PipelineContext:
        current = context
        for stage in self.stages:
            current = stage.process(current)
        self.event_bus.publish(current.to_final_decision())
        return current

    def create_context(
        self,
        candles: list[Candle],
        stock_meta: StockMeta,
        technical_signal: TechnicalSignal,
        geopolitical_alert: GeopoliticalAlert | None = None,
    ) -> PipelineContext:
        return PipelineContext(
            candles=candles,
            stock_meta=stock_meta,
            technical_signal=technical_signal,
            geopolitical_alert=geopolitical_alert,
            confidence=technical_signal.confidence,
            position_size_multiplier=1.0,
        )
