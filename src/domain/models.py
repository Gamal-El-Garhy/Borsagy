from dataclasses import dataclass, field
from datetime import UTC, datetime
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
    name_ar: str = ""
    name_en: str = ""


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


@dataclass(frozen=True)
class BacktestTrade:
    ticker: str
    entry_timestamp: datetime
    exit_timestamp: datetime
    entry_price: float
    exit_price: float
    quantity: float
    net_pnl_egp: float
    net_return_pct: float
    exit_reason: str


@dataclass(frozen=True)
class BacktestReport:
    total_trades: int
    win_rate: float
    total_net_return_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    profit_factor: float
    trades: list[BacktestTrade] = field(default_factory=list)


@dataclass
class PaperTrade:
    ticker: str
    entry_price: float
    quantity: float
    opened_at: datetime
    status: str = "OPEN"
    id: int | None = None
    signal_id: int | None = None
    exit_price: float | None = None
    net_pnl_egp: float | None = None
    net_pnl_pct: float | None = None
    user_id: int | None = None


@dataclass(frozen=True)
class User:
    email: str
    password_hash: str
    full_name: str
    role: str = "user"
    id: int | None = None
    active_session_id: str | None = None
    active_sessions: tuple[str, ...] = ()
    current_session_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class StarredStock:
    user_id: int
    ticker: str
    id: int | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class PositionAdvice:
    ticker: str
    action_code: str
    gross_pnl_pct: float
    net_pnl_pct: float
    nearest_support: float | None
    nearest_resistance: float | None
    suggested_trailing_stop: float | None
    next_resistance_target: float | None
    shariah_status: ShariahStatus
    settlement_type: SettlementType
    warning_banners: list[str] = field(default_factory=list)
