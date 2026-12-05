import json
import os
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Engine, create_engine, event, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from ...domain.models import (
    Candle,
    FinalDecision,
    PaperTrade,
    SettlementType,
    StarredStock,
    User,
)
from ...domain.ports import (
    ICandleRepository,
    IPaperTradeRepository,
    ISignalRepository,
    IStarredRepository,
    IUserRepository,
)
from ...domain.watchlist import STARTER_STOCKS, get_stock_meta
from .orm_models import (
    Base,
    CandleRow,
    PaperTradeRow,
    SignalLogRow,
    StarredStockRow,
    StockRow,
    UserRow,
)


class SqlAlchemyRepository(
    ICandleRepository,
    ISignalRepository,
    IPaperTradeRepository,
    IUserRepository,
    IStarredRepository,
):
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
        self._ensure_active_sessions()
        self._ensure_user_scoped_paper_trades()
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

    def _ensure_user_scoped_paper_trades(self) -> None:
        columns = {
            column["name"]
            for column in inspect(self.engine).get_columns("paper_trades")
        }
        if "user_id" not in columns:
            with self.engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE paper_trades ADD COLUMN "
                        "user_id INTEGER REFERENCES users(id)"
                    )
                )
        indexes = {
            index["name"]
            for index in inspect(self.engine).get_indexes("paper_trades")
        }
        if "ix_paper_trades_user_id" not in indexes:
            paper_trade_table = Base.metadata.tables["paper_trades"]
            user_id_index = next(
                index
                for index in paper_trade_table.indexes
                if index.name == "ix_paper_trades_user_id"
            )
            user_id_index.create(self.engine)

    def _ensure_active_sessions(self) -> None:
        columns = {
            column["name"] for column in inspect(self.engine).get_columns("users")
        }
        if "active_sessions" not in columns:
            with self.engine.begin() as connection:
                connection.exec_driver_sql(
                    "ALTER TABLE users ADD COLUMN active_sessions TEXT"
                )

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
            self._ensure_stock_row(session, trade.ticker)
            row = (
                session.get(PaperTradeRow, trade.id)
                if trade.id is not None
                else None
            )
            if row is None:
                row = PaperTradeRow(
                    ticker=trade.ticker,
                    user_id=trade.user_id,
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
        return self._get_paper_trades(ticker, user_id=None, scoped=False)

    def get_user_paper_trades(self, user_id: int | None) -> Sequence[PaperTrade]:
        return self._get_paper_trades(ticker=None, user_id=user_id, scoped=True)

    def _get_paper_trades(
        self,
        ticker: str | None,
        user_id: int | None,
        scoped: bool,
    ) -> Sequence[PaperTrade]:
        statement = select(PaperTradeRow).order_by(PaperTradeRow.opened_at)
        if ticker is not None:
            statement = statement.where(PaperTradeRow.ticker == ticker)
        if scoped:
            statement = statement.where(PaperTradeRow.user_id == user_id)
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
                    user_id=row.user_id,
                )
                for row in rows
            ]

    def create_user(self, user: User) -> User:
        try:
            with self.session_factory.begin() as session:
                row = UserRow(
                    email=user.email,
                    password_hash=user.password_hash,
                    full_name=user.full_name,
                    role=user.role,
                    active_session_id=user.active_session_id,
                    active_sessions=json.dumps(
                        list(user.active_sessions)
                        or (
                            [user.active_session_id]
                            if user.active_session_id is not None
                            else []
                        ),
                        separators=(",", ":"),
                    ),
                    created_at=user.created_at,
                )
                session.add(row)
                session.flush()
                created = self._user_from_row(row)
            return created
        except IntegrityError as exc:
            raise ValueError("Email already registered") from exc

    def get_user_by_email(self, email: str) -> User | None:
        with self.session_factory() as session:
            row = session.scalar(select(UserRow).where(UserRow.email == email))
            return self._user_from_row(row) if row is not None else None

    def get_user_by_id(self, user_id: int) -> User | None:
        with self.session_factory() as session:
            row = session.get(UserRow, user_id)
            return self._user_from_row(row) if row is not None else None

    def set_active_sessions(
        self,
        user_id: int,
        session_ids: Sequence[str],
    ) -> None:
        active_sessions = list(dict.fromkeys(session_ids))
        with self.session_factory.begin() as session:
            row = session.get(UserRow, user_id)
            if row is None:
                raise KeyError(f"Unknown user id: {user_id}")
            row.active_sessions = json.dumps(active_sessions, separators=(",", ":"))
            row.active_session_id = active_sessions[-1] if active_sessions else None

    def update_password_and_clear_sessions(
        self,
        user_id: int,
        password_hash: str,
    ) -> None:
        with self.session_factory.begin() as session:
            row = session.get(UserRow, user_id)
            if row is None:
                raise KeyError(f"Unknown user id: {user_id}")
            row.password_hash = password_hash
            row.active_sessions = "[]"
            row.active_session_id = None

    def get_starred_stocks(self, user_id: int) -> Sequence[StarredStock]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(StarredStockRow)
                .where(StarredStockRow.user_id == user_id)
                .order_by(StarredStockRow.created_at, StarredStockRow.id)
            ).all()
            return [self._starred_from_row(row) for row in rows]

    def add_starred_stock(self, user_id: int, ticker: str) -> StarredStock:
        try:
            with self.session_factory.begin() as session:
                if session.get(UserRow, user_id) is None:
                    raise KeyError(f"Unknown user id: {user_id}")
                self._ensure_stock_row(session, ticker)
                row = session.scalar(
                    select(StarredStockRow).where(
                        StarredStockRow.user_id == user_id,
                        StarredStockRow.ticker == ticker,
                    )
                )
                if row is None:
                    row = StarredStockRow(user_id=user_id, ticker=ticker)
                    session.add(row)
                    session.flush()
                starred = self._starred_from_row(row)
            return starred
        except IntegrityError:
            existing = next(
                (
                    stock
                    for stock in self.get_starred_stocks(user_id)
                    if stock.ticker == ticker
                ),
                None,
            )
            if existing is not None:
                return existing
            raise

    def remove_starred_stock(self, user_id: int, ticker: str) -> bool:
        with self.session_factory.begin() as session:
            row = session.scalar(
                select(StarredStockRow).where(
                    StarredStockRow.user_id == user_id,
                    StarredStockRow.ticker == ticker,
                )
            )
            if row is None:
                return False
            session.delete(row)
            return True

    @staticmethod
    def _ensure_stock_row(session: Session, ticker: str) -> StockRow:
        row = session.get(StockRow, ticker)
        if row is not None:
            return row
        stock = get_stock_meta(ticker)
        bounds = stock.reference_bounds
        row = StockRow(
            ticker=stock.ticker,
            sector=stock.sector,
            shariah_status=stock.shariah_status.value,
            settlement_type=SettlementType.T2.value,
            min_bound=bounds[0] if bounds else None,
            max_bound=bounds[1] if bounds else None,
        )
        session.add(row)
        session.flush()
        return row

    @staticmethod
    def _user_from_row(row: UserRow) -> User:
        if row.active_sessions is None:
            active_sessions = (
                (row.active_session_id,) if row.active_session_id else ()
            )
        else:
            try:
                decoded_sessions = json.loads(row.active_sessions)
            except json.JSONDecodeError:
                decoded_sessions = []
            active_sessions = (
                tuple(dict.fromkeys(item for item in decoded_sessions if item))
                if isinstance(decoded_sessions, list)
                and all(isinstance(item, str) for item in decoded_sessions)
                else ()
            )
        return User(
            id=row.id,
            email=row.email,
            password_hash=row.password_hash,
            full_name=row.full_name,
            role=row.role,
            active_session_id=row.active_session_id,
            active_sessions=active_sessions,
            created_at=SqlAlchemyRepository._aware_timestamp(row.created_at),
        )

    @staticmethod
    def _starred_from_row(row: StarredStockRow) -> StarredStock:
        return StarredStock(
            id=row.id,
            user_id=row.user_id,
            ticker=row.ticker,
            created_at=SqlAlchemyRepository._aware_timestamp(row.created_at),
        )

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
