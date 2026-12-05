from collections.abc import Sequence
from datetime import UTC, datetime
from io import BytesIO
from math import isfinite
from pathlib import PurePath
from zipfile import BadZipFile

import pandas as pd

from ...domain.models import PaperTrade
from ...domain.ports import IPaperTradeRepository
from ...domain.watchlist import STARTER_TICKERS


class PortfolioRowLimitError(ValueError):
    """Raised when an import exceeds the supported number of rows."""


class ExcelPortfolioAdapter:
    MAX_IMPORT_ROWS = 1000
    FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
    HEADER_ALIASES = {
        "ticker": "ticker",
        "symbol": "ticker",
        "stock": "ticker",
        "السهم": "ticker",
        "quantity": "quantity",
        "qty": "quantity",
        "الكمية": "quantity",
        "entry_price": "entry_price",
        "entry price": "entry_price",
        "سعر الشراء": "entry_price",
    }

    def __init__(self, repository: IPaperTradeRepository) -> None:
        self.repository = repository

    def parse_file(
        self,
        file_name: str,
        content: bytes,
        opened_at: datetime | None = None,
    ) -> list[PaperTrade]:
        extension = PurePath(file_name).suffix.casefold()
        try:
            if extension == ".csv":
                frame = pd.read_csv(BytesIO(content), encoding="utf-8-sig")
            elif extension == ".xlsx":
                frame = pd.read_excel(BytesIO(content), engine="openpyxl")
            else:
                raise ValueError("Portfolio import supports only .xlsx and .csv")
        except (BadZipFile, OSError, UnicodeDecodeError, pd.errors.ParserError) as exc:
            raise ValueError(f"Unable to parse portfolio file {file_name}") from exc

        if len(frame.index) > self.MAX_IMPORT_ROWS:
            raise PortfolioRowLimitError(
                f"Portfolio import cannot exceed {self.MAX_IMPORT_ROWS} rows"
            )

        renamed = {
            column: self.HEADER_ALIASES.get(str(column).strip().casefold())
            for column in frame.columns
        }
        frame = frame.rename(columns={
            original: canonical
            for original, canonical in renamed.items()
            if canonical is not None
        })
        required = {"ticker", "quantity", "entry_price"}
        missing = required.difference(frame.columns)
        if missing:
            raise ValueError(f"Portfolio file is missing required columns: {sorted(missing)}")

        timestamp = opened_at or datetime.now(UTC)
        trades: list[PaperTrade] = []
        for row_number, row in enumerate(frame.itertuples(index=False), start=2):
            values = row._asdict()
            raw_ticker = values.get("ticker")
            if pd.isna(raw_ticker):
                raise ValueError(f"Portfolio row {row_number} has no ticker")
            ticker = self._normalize_ticker(str(raw_ticker))
            try:
                quantity = float(values["quantity"])
                entry_price = float(values["entry_price"])
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Portfolio row {row_number} has invalid quantity or entry_price"
                ) from exc
            if not isfinite(quantity) or quantity <= 0:
                raise ValueError(f"Portfolio row {row_number} quantity must be positive")
            if not isfinite(entry_price) or entry_price <= 0:
                raise ValueError(f"Portfolio row {row_number} entry_price must be positive")
            trades.append(
                PaperTrade(
                    ticker=ticker,
                    entry_price=entry_price,
                    quantity=quantity,
                    opened_at=timestamp,
                )
            )
        return trades

    def import_file(
        self,
        file_name: str,
        content: bytes,
        opened_at: datetime | None = None,
        user_id: int | None = None,
    ) -> list[PaperTrade]:
        trades = self.parse_file(file_name, content, opened_at)
        for trade in trades:
            trade.user_id = user_id
            self.repository.save_paper_trade(trade)
        return trades

    def export_file(
        self,
        holdings: Sequence[PaperTrade],
        file_format: str,
    ) -> tuple[bytes, str, str]:
        normalized_format = file_format.casefold().lstrip(".")
        if normalized_format not in {"xlsx", "csv"}:
            raise ValueError("Portfolio export format must be xlsx or csv")
        frame = pd.DataFrame(
            [
                {
                    "ticker": trade.ticker,
                    "quantity": trade.quantity,
                    "entry_price": trade.entry_price,
                }
                for trade in holdings
            ],
            columns=["ticker", "quantity", "entry_price"],
        )
        for column in frame.columns:
            frame[column] = frame[column].map(self._sanitize_cell)
        if normalized_format == "csv":
            return (
                frame.to_csv(index=False).encode("utf-8-sig"),
                "text/csv; charset=utf-8",
                "portfolio.csv",
            )
        buffer = BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            frame.to_excel(writer, index=False, sheet_name="Portfolio")
        return (
            buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "portfolio.xlsx",
        )

    @staticmethod
    def _normalize_ticker(ticker: str) -> str:
        normalized = ticker.strip().upper()
        if not normalized.endswith(".CA"):
            normalized = f"{normalized}.CA"
        if normalized not in STARTER_TICKERS:
            raise ValueError(f"Unsupported portfolio ticker: {ticker}")
        return normalized

    @classmethod
    def _sanitize_cell(cls, value: object) -> object:
        if isinstance(value, str) and value.startswith(cls.FORMULA_PREFIXES):
            return f"'{value}"
        return value
