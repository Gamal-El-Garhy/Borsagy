from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class ShariahStatus(StrEnum):
    EGX33_VERIFIED = "EGX33_VERIFIED"
    NON_EGX33_UNVERIFIED = "NON_EGX33_UNVERIFIED"


class SettlementType(StrEnum):
    T0 = "T0"
    T2 = "T2"


class SignalDirection(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass(frozen=True)
class StockMeta:
    ticker: str
    sector: str
    shariah_status: ShariahStatus
    reference_bounds: tuple[float, float] | None = None


@dataclass(frozen=True)
class Candle:
    ticker: str
    timestamp: datetime
    timeframe: str
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class TechnicalSignal:
    ticker: str
    direction: SignalDirection
    confidence: float
    rationale: str = ""


@dataclass(frozen=True)
class GeopoliticalAlert:
    ticker: str
    high_risk: bool
    rationale: str = ""


@dataclass
class FinalDecision:
    ticker: str
    direction: SignalDirection
    confidence: float
    position_size_multiplier: float
    shariah_status: ShariahStatus
    settlement_type: SettlementType
    warning_banners: list[str] = field(default_factory=list)
    veto_reason: str | None = None
    warning: bool = False
    settlement_tag: str | None = None

    def __post_init__(self) -> None:
        if self.settlement_tag is None:
            self.settlement_tag = self.settlement_type.value
