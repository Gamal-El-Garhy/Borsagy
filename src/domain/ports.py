from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from .models import (
    Candle,
    FinalDecision,
    GeopoliticalAlert,
    PaperTrade,
    StarredStock,
    TechnicalSignal,
    User,
)


class IMarketDataProvider(ABC):
    @abstractmethod
    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> Sequence[Candle]:
        """Return confirmed, normalized EGP candles."""


class INewsProvider(ABC):
    @abstractmethod
    def fetch(
        self,
        topics: Sequence[str],
        as_of: datetime,
    ) -> Sequence[GeopoliticalAlert]:
        """Return ticker-specific macro and geopolitical alerts."""


class ISignalStrategy(ABC):
    @abstractmethod
    def evaluate(self, context: Any) -> TechnicalSignal:
        """Evaluate one market context and return a technical signal."""


class IPipelineStage(ABC):
    @abstractmethod
    def process(self, context: Any) -> Any:
        """Apply one risk or compliance stage to a decision context."""


class IEventSubscriber(ABC):
    @abstractmethod
    def handle(self, event: Any) -> None:
        """Accept an already-built domain event."""


class ILLMProvider(ABC):
    """Future-only interface for a replaceable LLM integration."""

    @abstractmethod
    def generate(self, prompt: str, **kwargs: Any) -> str:
        """Generate a text response from a prompt."""


class ICandleRepository(ABC):
    @abstractmethod
    def upsert_candle(self, candle: Candle) -> None:
        """Insert or update one unique ticker/timeframe/timestamp candle."""

    @abstractmethod
    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> Sequence[Candle]:
        """Read candles ordered by timestamp within the inclusive range."""


class ISignalRepository(ABC):
    @abstractmethod
    def save_signal(self, signal: FinalDecision) -> int:
        """Persist a signal log and return its generated identifier."""


class IPaperTradeRepository(ABC):
    @abstractmethod
    def save_paper_trade(self, trade: PaperTrade) -> int:
        """Persist or update one paper trade and return its identifier."""

    @abstractmethod
    def get_paper_trades(self, ticker: str | None = None) -> Sequence[PaperTrade]:
        """Read paper trades, optionally filtered by ticker."""

    @abstractmethod
    def get_user_paper_trades(self, user_id: int | None) -> Sequence[PaperTrade]:
        """Read only one account's trades; None means legacy anonymous trades."""


class IUserRepository(ABC):
    @abstractmethod
    def create_user(self, user: User) -> User:
        """Create a user and return it with its generated identifier."""

    @abstractmethod
    def get_user_by_email(self, email: str) -> User | None:
        """Look up one user by normalized email."""

    @abstractmethod
    def get_user_by_id(self, user_id: int) -> User | None:
        """Look up one user by primary key."""

    @abstractmethod
    def set_active_sessions(
        self,
        user_id: int,
        session_ids: Sequence[str],
    ) -> None:
        """Replace the user's active login sessions."""

    @abstractmethod
    def update_password_and_clear_sessions(
        self,
        user_id: int,
        password_hash: str,
    ) -> None:
        """Replace a password hash and revoke all active sessions atomically."""


class IStarredRepository(ABC):
    @abstractmethod
    def get_starred_stocks(self, user_id: int) -> Sequence[StarredStock]:
        """Return one user's starred stocks."""

    @abstractmethod
    def add_starred_stock(self, user_id: int, ticker: str) -> StarredStock:
        """Star a ticker for one user, idempotently."""

    @abstractmethod
    def remove_starred_stock(self, user_id: int, ticker: str) -> bool:
        """Remove a user's ticker and report whether it existed."""
