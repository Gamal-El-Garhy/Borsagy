import os
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from ...domain.models import Candle, FinalDecision, PaperTrade, SettlementType
from ...domain.ports import ICandleRepository, IPaperTradeRepository, ISignalRepository
from ...domain.watchlist import STARTER_STOCKS, get_stock_meta
from .orm_models import Base, CandleRow, PaperTradeRow, SignalLogRow, StockRow


class SqlAlchemyRepository(ICandleRepository, ISignalRepository, IPaperTradeRepository):
    """Persistence adapter whose operations each own a short-lived SQLAlchemy Session."""

    def __init__(
        self,
        database_url: str | None = None,
        settlement_types: dict[str, SettlementType] | None = None,
    ) -> None:
        self.database_url: str = (
            database_url or os.getenv("DATABASE_URL") or "sqlite:///:memory:"
        )
        self.engine: Engine
        if self.database_url in {"sqlite://", "sqlite:///:memory:"}:
            self.engine = create_engine(
                self.database_url,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        else:
            self.engine = create_engine(self.database_url)
        if self.database_url.startswith("sqlite"):
            event.listen(self.engine, "connect", self._enable_sqlite_foreign_keys)
        self.session_factory = sessionmaker(
            bind=self.engine,
            class_=Session,
            expire_on_commit=False,
        )
        Base.metadata.create_all(self.engine)
        self._seed_stocks(settlement_types or {})

    @staticmethod
    def _enable_sqlite_foreign_keys(connection: object, record: object) -> None:
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def _seed_stocks(self, settlement_types: dict[str, SettlementType]) -> None:
        with self.session_factory.begin() as session:
            for stock in STARTER_STOCKS:
                bounds = stock.reference_bounds
                row = session.get(StockRow, stock.ticker)
                if row is None:
                    row = StockRow(ticker=stock.ticker)
                    session.add(row)
                row.sector = stock.sector
                row.shariah_status = stock.shariah_status.value
                row.settlement_type = settlement_types.get(
                    stock.ticker,
                    SettlementType.T2,
                ).value
                row.min_bound = bounds[0] if bounds else None
                row.max_bound = bounds[1] if bounds else None

    def upsert_candle(self, candle: Candle) -> None:
        with self.session_factory.begin() as session:
            row = session.scalar(
                select(CandleRow).where(
                    CandleRow.ticker == candle.ticker,
                    CandleRow.timeframe == candle.timeframe,
                    CandleRow.timestamp == candle.timestamp,
                )
            )
            if row is None:
                row = CandleRow(
                    ticker=candle.ticker,
                    timeframe=candle.timeframe,
                    timestamp=candle.timestamp,
                    open=candle.open,
                    high=candle.high,
                    low=candle.low,
                    close=candle.close,
                    volume=candle.volume,
                )
                session.add(row)
            else:
                row.open = candle.open
                row.high = candle.high
                row.low = candle.low
                row.close = candle.close
                row.volume = candle.volume

    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> Sequence[Candle]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(CandleRow)
                .where(
                    CandleRow.ticker == ticker,
                    CandleRow.timeframe == timeframe,
                    CandleRow.timestamp >= start,
                    CandleRow.timestamp <= end,
                )
                .order_by(CandleRow.timestamp)
            ).all()
            return [
                Candle(
                    ticker=row.ticker,
                    timestamp=self._aware_timestamp(row.timestamp),
                    timeframe=row.timeframe,
                    open=row.open,
                    high=row.high,
                    low=row.low,
                    close=row.close,
                    volume=row.volume,
                )
                for row in rows
            ]

    def save_signal(self, signal: FinalDecision) -> int:
        with self.session_factory.begin() as session:
            row = SignalLogRow(
                ticker=signal.ticker,
                created_at=datetime.now(UTC),
                direction=self._enum_value(signal.direction),
                confidence=signal.confidence,
                shariah_badge=self._enum_value(signal.shariah_status),
                geopolitics_warning=signal.warning,
                veto_reason=signal.veto_reason,
            )
            session.add(row)
            session.flush()
            return row.id

    def save_paper_trade(self, trade: PaperTrade) -> int:
        if trade.status not in {"OPEN", "CLOSED"}:
            raise ValueError("PaperTrade status must be OPEN or CLOSED")
        with self.session_factory.begin() as session:
            if session.get(StockRow, trade.ticker) is None:
                stock = get_stock_meta(trade.ticker)
                bounds = stock.reference_bounds
                session.add(
                    StockRow(
                        ticker=stock.ticker,
                        sector=stock.sector,
                        shariah_status=stock.shariah_status.value,
                        settlement_type=SettlementType.T2.value,
                        min_bound=bounds[0] if bounds else None,
                        max_bound=bounds[1] if bounds else None,
                    )
                )
                session.flush()
            row = (
                session.get(PaperTradeRow, trade.id)
                if trade.id is not None
                else None
            )
            if row is None:
                row = PaperTradeRow(
                    ticker=trade.ticker,
                    signal_id=trade.signal_id,
                    entry_price=trade.entry_price,
                    quantity=trade.quantity,
                    opened_at=trade.opened_at,
                    status=trade.status,
                    exit_price=trade.exit_price,
                    net_pnl_egp=trade.net_pnl_egp,
                    net_pnl_pct=trade.net_pnl_pct,
                )
                session.add(row)
            else:
                row.status = trade.status
                row.exit_price = trade.exit_price
                row.net_pnl_egp = trade.net_pnl_egp
                row.net_pnl_pct = trade.net_pnl_pct
            session.flush()
            trade.id = row.id
            return row.id

    def get_paper_trades(self, ticker: str | None = None) -> Sequence[PaperTrade]:
        statement = select(PaperTradeRow).order_by(PaperTradeRow.opened_at)
        if ticker is not None:
            statement = statement.where(PaperTradeRow.ticker == ticker)
        with self.session_factory() as session:
            rows = session.scalars(statement).all()
            return [
                PaperTrade(
                    id=row.id,
                    ticker=row.ticker,
                    signal_id=row.signal_id,
                    entry_price=row.entry_price,
                    quantity=row.quantity,
                    opened_at=self._aware_timestamp(row.opened_at),
                    status=row.status,
                    exit_price=row.exit_price,
                    net_pnl_egp=row.net_pnl_egp,
                    net_pnl_pct=row.net_pnl_pct,
                )
                for row in rows
            ]

    def close(self) -> None:
        self.engine.dispose()

    @staticmethod
    def _enum_value(value: object) -> str:
        return str(getattr(value, "value", value))

    @staticmethod
    def _aware_timestamp(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
