from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from .models import Candle, TechnicalSignal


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
    ) -> Sequence[Any]:
        """Return macro and geopolitical news items."""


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
