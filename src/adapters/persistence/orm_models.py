from datetime import UTC, datetime

from sqlalchemy import (
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="user")
    active_session_id: Mapped[str | None] = mapped_column(String(36))
    active_sessions: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    paper_trades: Mapped[list["PaperTradeRow"]] = relationship(back_populates="user")
    starred_stocks: Mapped[list["StarredStockRow"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class StockRow(Base):
    __tablename__ = "stocks"

    ticker: Mapped[str] = mapped_column(String(32), primary_key=True)
    sector: Mapped[str] = mapped_column(String(128), nullable=False)
    shariah_status: Mapped[str] = mapped_column(String(32), nullable=False)
    settlement_type: Mapped[str] = mapped_column(String(8), nullable=False)
    min_bound: Mapped[float | None] = mapped_column(Float)
    max_bound: Mapped[float | None] = mapped_column(Float)

    candles: Mapped[list["CandleRow"]] = relationship(back_populates="stock")
    signal_logs: Mapped[list["SignalLogRow"]] = relationship(back_populates="stock")
    paper_trades: Mapped[list["PaperTradeRow"]] = relationship(back_populates="stock")
    starred_stocks: Mapped[list["StarredStockRow"]] = relationship(
        back_populates="stock",
    )


class StarredStockRow(Base):
    __tablename__ = "starred_stocks"
    __table_args__ = (
        UniqueConstraint("user_id", "ticker", name="uq_starred_user_ticker"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    ticker: Mapped[str] = mapped_column(
        ForeignKey("stocks.ticker"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    user: Mapped[UserRow] = relationship(back_populates="starred_stocks")
    stock: Mapped[StockRow] = relationship(back_populates="starred_stocks")


class CandleRow(Base):
    __tablename__ = "candles"
    __table_args__ = (
        UniqueConstraint(
            "ticker",
            "timeframe",
            "timestamp",
            name="uq_candle_ticker_timeframe_timestamp",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(ForeignKey("stocks.ticker"), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(nullable=False, index=True)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float] = mapped_column(Float, nullable=False)

    stock: Mapped[StockRow] = relationship(back_populates="candles")


class SignalLogRow(Base):
    __tablename__ = "signal_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(ForeignKey("stocks.ticker"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    shariah_badge: Mapped[str] = mapped_column(String(32), nullable=False)
    geopolitics_warning: Mapped[bool] = mapped_column(nullable=False, default=False)
    veto_reason: Mapped[str | None] = mapped_column(String(512))
    target_price: Mapped[float | None] = mapped_column(Float)
    stop_loss: Mapped[float | None] = mapped_column(Float)

    stock: Mapped[StockRow] = relationship(back_populates="signal_logs")
    paper_trades: Mapped[list["PaperTradeRow"]] = relationship(back_populates="signal")


class PaperTradeRow(Base):
    __tablename__ = "paper_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(ForeignKey("stocks.ticker"), nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("signal_logs.id"))
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    opened_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="OPEN")
    exit_price: Mapped[float | None] = mapped_column(Float)
    net_pnl_egp: Mapped[float | None] = mapped_column(Float)
    net_pnl_pct: Mapped[float | None] = mapped_column(Float)

    stock: Mapped[StockRow] = relationship(back_populates="paper_trades")
    signal: Mapped[SignalLogRow | None] = relationship(back_populates="paper_trades")
    user: Mapped[UserRow | None] = relationship(back_populates="paper_trades")
