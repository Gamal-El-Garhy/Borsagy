import logging
import os
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.requests import Request

from ..adapters.data.composite_provider import CompositeMarketDataProvider
from ..adapters.data.egx_indices_adapter import EGXIndicesAdapter
from ..adapters.data.excel_portfolio import (
    ExcelPortfolioAdapter,
    PortfolioRowLimitError,
)
from ..adapters.data.macro_news_adapter import MacroNewsAdapter
from ..adapters.data.tradingview_adapter import TradingViewAdapter
from ..adapters.data.yfinance_adapter import YFinanceAdapter
from ..adapters.persistence.sqlalchemy_repo import SqlAlchemyRepository
from ..advisor.position_advisor import PositionAdvisor
from ..backtesting.engine import BacktestEngine
from ..domain.models import (
    BacktestReport,
    BacktestTrade,
    Candle,
    PaperTrade,
    PositionAdvice,
    SettlementType,
    ShariahStatus,
    SignalDirection,
    StockMeta,
    TechnicalSignal,
)
from ..domain.ports import IMarketDataProvider, INewsProvider, IPaperTradeRepository
from ..domain.watchlist import (
    ALL_STOCKS,
    filter_stocks,
    get_stock_meta,
)
from ..pipeline.batch_scanner import BatchScanner
from ..pipeline.runner import PipelineRunner
from ..portfolio.manager import PortfolioManager, PortfolioSummary
from ..strategies.engine import StrategyEngine
from ..strategies.higher_close_volume import HigherCloseVolumeStrategy
from ..strategies.swing_retest import SwingRetestStrategy

CAIRO_TZ = ZoneInfo("Africa/Cairo")
MAX_TRACKED_RATE_LIMIT_CLIENTS = 5000
RATE_LIMIT_CLEANUP_INTERVAL_SECONDS = 60.0
MAX_PORTFOLIO_IMPORT_BYTES = 5 * 1024 * 1024


@dataclass
class ApiServices:
    repository: IPaperTradeRepository
    market_data: IMarketDataProvider
    news_provider: INewsProvider
    strategy_engine: StrategyEngine
    pipeline_runner: PipelineRunner
    advisor: PositionAdvisor
    backtest_engine: BacktestEngine
    portfolio_manager: PortfolioManager
    excel_adapter: ExcelPortfolioAdapter
    settlement_types: dict[str, SettlementType]
    indices_adapter: EGXIndicesAdapter = field(default_factory=EGXIndicesAdapter)


class StockResponse(BaseModel):
    ticker: str
    name_ar: str
    name_en: str
    sector: str
    shariah_status: ShariahStatus
    settlement_type: SettlementType


class CandleResponse(BaseModel):
    ticker: str
    timeframe: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class PriceLevelResponse(BaseModel):
    timestamp: datetime
    price: float
    kind: Literal["support", "resistance"]


class ScanResponse(BaseModel):
    ticker: str
    name_ar: str
    name_en: str
    direction: SignalDirection
    confidence: float
    last_close: float | None
    daily_change_pct: float | None
    position_size_multiplier: float
    shariah_status: ShariahStatus
    settlement_type: SettlementType
    warning_banners: list[str]
    veto_reason: str | None
    rationale: str


class AdviceRequest(BaseModel):
    ticker: str
    entry_price: float = Field(gt=0)
    timeframe: Literal["1d", "1h"] = "1d"
    start: datetime | None = None
    end: datetime | None = None


class AdviceResponse(BaseModel):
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
    warning_banners: list[str]


class BacktestRequest(BaseModel):
    ticker: str
    timeframe: Literal["1d", "1h"] = "1d"
    start: datetime
    end: datetime


class BacktestTradeResponse(BaseModel):
    ticker: str
    entry_timestamp: datetime
    exit_timestamp: datetime
    entry_price: float
    exit_price: float
    quantity: float
    net_pnl_egp: float
    net_return_pct: float
    exit_reason: str


class BacktestResponse(BaseModel):
    ticker: str
    start: datetime
    end: datetime
    total_trades: int
    win_rate: float
    total_net_return_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    profit_factor: float | Literal["Infinity"]
    trades: list[BacktestTradeResponse]


class AddPositionRequest(BaseModel):
    ticker: str
    quantity: float = Field(gt=0)
    entry_price: float = Field(gt=0)


class ClosePositionRequest(BaseModel):
    exit_price: float | None = Field(default=None, gt=0)


class PaperTradeResponse(BaseModel):
    id: int | None
    ticker: str
    entry_price: float
    quantity: float
    opened_at: datetime
    status: str
    signal_id: int | None
    exit_price: float | None
    net_pnl_egp: float | None
    net_pnl_pct: float | None


class PortfolioHoldingResponse(BaseModel):
    ticker: str
    name_ar: str
    name_en: str
    quantity: float
    entry_price: float
    current_price: float
    market_value: float
    cost_basis: float
    net_pnl_egp: float
    net_pnl_pct: float
    sector: str
    shariah_status: ShariahStatus
    trade_id: int | None


class PortfolioResponse(BaseModel):
    total_market_value: float
    cost_basis: float
    net_pnl_egp: float
    net_pnl_pct: float
    shariah_breakdown: dict[str, float]
    sector_allocation: dict[str, float]
    concentration_warnings: list[str]
    holdings: list[PortfolioHoldingResponse]


def build_services() -> ApiServices:
    load_dotenv()
    repository = SqlAlchemyRepository()
    market_data = CompositeMarketDataProvider(YFinanceAdapter(), TradingViewAdapter())
    strategy_engine = StrategyEngine(
        [SwingRetestStrategy(), HigherCloseVolumeStrategy()]
    )
    portfolio_manager = PortfolioManager()
    return ApiServices(
        repository=repository,
        market_data=market_data,
        news_provider=MacroNewsAdapter(),
        strategy_engine=strategy_engine,
        pipeline_runner=PipelineRunner(),
        advisor=PositionAdvisor(),
        backtest_engine=BacktestEngine(strategy_engine),
        portfolio_manager=portfolio_manager,
        excel_adapter=ExcelPortfolioAdapter(repository),
        settlement_types={stock.ticker: SettlementType.T2 for stock in ALL_STOCKS},
        indices_adapter=EGXIndicesAdapter(),
    )


def create_app(services: ApiServices | None = None) -> FastAPI:
    app = FastAPI(title="Borsagy API", version="1.0.0")
    app.state.services = services or build_services()
    allowed_origins = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ALLOWED_ORIGINS",
            "http://localhost:8501,http://127.0.0.1:8501",
        ).split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type"],
    )

    rate_limit = int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "120"))
    request_counts: dict[str, tuple[int, int]] = {}
    last_rate_limit_cleanup = time.monotonic()

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger(__name__).error(
            "Unhandled exception processing %s %s",
            request.method,
            request.url.path,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    @app.middleware("http")
    async def enforce_rate_limit(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        nonlocal last_rate_limit_cleanup
        if request.url.path == "/health":
            return await call_next(request)
        minute = int(time.time() // 60)
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        if now - last_rate_limit_cleanup >= RATE_LIMIT_CLEANUP_INTERVAL_SECONDS:
            stale_clients = [
                ip
                for ip, (seen_minute, _) in request_counts.items()
                if seen_minute < minute - 1
            ]
            for ip in stale_clients:
                del request_counts[ip]
            last_rate_limit_cleanup = now

        prior_minute, prior_count = request_counts.get(client, (minute, 0))
        count = prior_count + 1 if prior_minute == minute else 1
        if client not in request_counts and len(request_counts) >= MAX_TRACKED_RATE_LIMIT_CLIENTS:
            request_counts.pop(next(iter(request_counts)))
        request_counts[client] = (minute, count)
        if count > rate_limit:
            return Response(
                content='{"detail":"Rate limit exceeded"}',
                status_code=429,
                media_type="application/json",
            )
        return await call_next(request)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/stocks", response_model=list[StockResponse])
    def stocks(
        index: Literal["STARTER8", "EGX30", "EGX33", "EGX70", "EGX100"] = "STARTER8",
        shariah_only: bool = False,
    ) -> list[StockResponse]:
        current_services: ApiServices = app.state.services
        merged_stocks = {stock.ticker: stock for stock in filter_stocks(index)}
        for ticker in current_services.indices_adapter.fetch(index):
            stock = get_stock_meta(ticker)
            if index == "EGX33":
                stock = replace(stock, shariah_status=ShariahStatus.EGX33_VERIFIED)
            merged_stocks[stock.ticker] = stock
        selected_stocks = [
            stock
            for stock in merged_stocks.values()
            if not shariah_only or stock.shariah_status == ShariahStatus.EGX33_VERIFIED
        ]
        return [
            StockResponse(
                ticker=stock.ticker,
                name_ar=stock.name_ar or stock.ticker,
                name_en=stock.name_en or stock.ticker,
                sector=stock.sector,
                shariah_status=stock.shariah_status,
                settlement_type=current_services.settlement_types.get(
                    stock.ticker,
                    SettlementType.T2,
                ),
            )
            for stock in selected_stocks
        ]

    @app.get("/scan", response_model=list[ScanResponse])
    def scan(
        timeframe: Literal["1d", "1h"] = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
        index: Literal["STARTER8", "EGX30", "EGX33", "EGX70", "EGX100"] = "STARTER8",
        shariah_only: bool = False,
    ) -> list[ScanResponse]:
        current_services: ApiServices = app.state.services
        start_value, end_value = _resolve_range(start, end, 365)
        index_stocks = {stock.ticker: stock for stock in filter_stocks(index)}
        for ticker in current_services.indices_adapter.fetch(index):
            stock = get_stock_meta(ticker)
            if index == "EGX33":
                stock = replace(stock, shariah_status=ShariahStatus.EGX33_VERIFIED)
            index_stocks[stock.ticker] = stock
        scan_stocks = [
            stock
            for stock in index_stocks.values()
            if not shariah_only or stock.shariah_status == ShariahStatus.EGX33_VERIFIED
        ]
        tickers = [stock.ticker for stock in scan_stocks]
        alerts = current_services.news_provider.fetch(tickers, end_value)

        stocks_by_ticker = {stock.ticker: stock for stock in scan_stocks}
        market_data_provider = current_services.market_data
        strategy_engine = current_services.strategy_engine

        def evaluate_ticker(
            ticker: str,
        ) -> tuple[StockMeta, list[Candle], TechnicalSignal]:
            stock = stocks_by_ticker[ticker]
            candles = list(
                market_data_provider.get_candles(
                    stock.ticker,
                    timeframe,
                    start_value,
                    end_value,
                )
            )
            signal = strategy_engine.evaluate(candles)
            if not signal.ticker:
                signal = TechnicalSignal(
                    stock.ticker,
                    SignalDirection.HOLD,
                    0.0,
                    "No candles available",
                )
            return stock, candles, signal

        scanner = BatchScanner(evaluator=evaluate_ticker, max_workers=8)
        scan_result = scanner.scan(tickers)
        results: list[ScanResponse] = []
        for stock in scan_stocks:
            evaluated = scan_result["results"].get(stock.ticker)
            if evaluated is None:
                continue
            _, candles, signal = evaluated
            alert = next(
                (item for item in alerts if item.ticker == stock.ticker),
                None,
            )
            context = current_services.pipeline_runner.create_context(
                candles,
                stock,
                signal,
                alert,
            )
            decision = current_services.pipeline_runner.run(context).to_final_decision()
            ordered_candles = sorted(candles, key=lambda candle: candle.timestamp)
            last_close = ordered_candles[-1].close if ordered_candles else None
            daily_change_pct = None
            if timeframe == "1d" and len(ordered_candles) > 1:
                previous_close = ordered_candles[-2].close
                if previous_close > 0:
                    daily_change_pct = (
                        (ordered_candles[-1].close - previous_close)
                        / previous_close
                        * 100.0
                    )
            results.append(
                ScanResponse(
                    ticker=decision.ticker,
                    name_ar=stock.name_ar or stock.ticker,
                    name_en=stock.name_en or stock.ticker,
                    direction=decision.direction,
                    confidence=decision.confidence,
                    last_close=last_close,
                    daily_change_pct=daily_change_pct,
                    position_size_multiplier=decision.position_size_multiplier,
                    shariah_status=decision.shariah_status,
                    settlement_type=decision.settlement_type,
                    warning_banners=decision.warning_banners,
                    veto_reason=decision.veto_reason,
                    rationale=signal.rationale,
                )
            )
        return results

    @app.get("/candles", response_model=list[CandleResponse])
    def candles(
        ticker: str,
        timeframe: Literal["1d", "1h"] = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[CandleResponse]:
        current_services: ApiServices = app.state.services
        meta = _get_stock(ticker)
        start_value, end_value = _resolve_range(start, end, 365)
        results = list(
            current_services.market_data.get_candles(
                meta.ticker,
                timeframe,
                start_value,
                end_value,
            )
        )
        return [_candle_response(candle) for candle in results]

    @app.get("/market-freshness")
    def market_freshness() -> dict[str, datetime | None]:
        current_services: ApiServices = app.state.services
        end = datetime.now(CAIRO_TZ)
        start = end - timedelta(days=14)
        candles_for_freshness = current_services.market_data.get_candles(
            "TMGH.CA",
            "1d",
            start,
            end,
        )
        latest = max(
            (candle.timestamp for candle in candles_for_freshness),
            default=None,
        )
        return {"latest_candle_timestamp": latest}

    @app.get("/chart-data")
    def chart_data(
        ticker: str,
        timeframe: Literal["1d", "1h"] = "1d",
        start: datetime | None = None,
        end: datetime | None = None,
        levels: Literal["nearest", "all"] = "nearest",
    ) -> dict[str, object]:
        current_services: ApiServices = app.state.services
        meta = _get_stock(ticker)
        start_value, end_value = _resolve_range(start, end, 365)
        candles_for_chart = sorted(
            current_services.market_data.get_candles(
                meta.ticker,
                timeframe,
                start_value,
                end_value,
            ),
            key=lambda candle: candle.timestamp,
        )
        pivot_highs, pivot_lows = SwingRetestStrategy(lookback=2).get_pivots(
            candles_for_chart
        )
        price_levels: list[PriceLevelResponse] = []
        for index, price in pivot_highs:
            price_levels.append(
                PriceLevelResponse(
                    timestamp=candles_for_chart[index].timestamp,
                    price=price,
                    kind="resistance",
                )
            )
        for index, price in pivot_lows:
            price_levels.append(
                PriceLevelResponse(
                    timestamp=candles_for_chart[index].timestamp,
                    price=price,
                    kind="support",
                )
            )
        last_close = candles_for_chart[-1].close if candles_for_chart else None
        supports = sorted(
            (
                level
                for level in price_levels
                if level.kind == "support"
                and last_close is not None
                and level.price < last_close
            ),
            key=lambda level: level.price,
            reverse=True,
        )[:2]
        resistances = sorted(
            (
                level
                for level in price_levels
                if level.kind == "resistance"
                and last_close is not None
                and level.price > last_close
            ),
            key=lambda level: level.price,
        )[:2]
        nearest_supports = [level.model_dump(mode="json") for level in supports]
        nearest_resistances = [level.model_dump(mode="json") for level in resistances]
        visible_levels = (
            price_levels if levels == "all" else [*supports, *resistances]
        )
        return {
            "candles": [
                _candle_response(candle).model_dump(mode="json")
                for candle in candles_for_chart
            ],
            "levels": [
                level.model_dump(mode="json") for level in visible_levels
            ],
            "nearest_supports": nearest_supports,
            "nearest_resistances": nearest_resistances,
        }

    @app.post("/advise", response_model=AdviceResponse)
    def advise(request: AdviceRequest) -> AdviceResponse:
        current_services: ApiServices = app.state.services
        meta = _get_stock(request.ticker)
        start_value, end_value = _resolve_range(
            request.start,
            request.end,
            180,
        )
        candles_for_ticker = list(
            current_services.market_data.get_candles(
                meta.ticker,
                request.timeframe,
                start_value,
                end_value,
            )
        )
        alerts = current_services.news_provider.fetch([meta.ticker], end_value)
        alert = next((item for item in alerts if item.ticker == meta.ticker), None)
        advice = current_services.advisor.advise(
            meta.ticker,
            request.entry_price,
            candles_for_ticker,
            meta,
            alert,
        )
        return _advice_response(advice)

    @app.post("/backtest", response_model=BacktestResponse)
    def backtest(request: BacktestRequest) -> BacktestResponse:
        current_services: ApiServices = app.state.services
        meta = _get_stock(request.ticker)
        start_value, end_value = _aware_cairo(request.start), _aware_cairo(request.end)
        if start_value > end_value:
            raise HTTPException(status_code=422, detail="start must not be after end")
        candle_slice = list(
            current_services.market_data.get_candles(
                meta.ticker,
                request.timeframe,
                start_value,
                end_value,
            )
        )
        report = current_services.backtest_engine.run(candle_slice)
        return _backtest_response(meta.ticker, start_value, end_value, report)

    @app.get("/portfolio", response_model=PortfolioResponse)
    def portfolio() -> PortfolioResponse:
        current_services: ApiServices = app.state.services
        trades = list(current_services.repository.get_paper_trades())
        open_tickers = sorted({trade.ticker for trade in trades if trade.status == "OPEN"})
        now = datetime.now(CAIRO_TZ)
        current_prices = _latest_prices(
            current_services.market_data,
            open_tickers,
            now,
        )
        missing_prices = set(open_tickers).difference(current_prices)
        if missing_prices:
            raise HTTPException(
                status_code=503,
                detail=f"No current prices available for: {', '.join(sorted(missing_prices))}",
            )
        alerts = current_services.news_provider.fetch(open_tickers, now) if open_tickers else []
        summary = current_services.portfolio_manager.summarize(
            trades,
            current_prices,
            alerts,
        )
        return _portfolio_response(summary)

    @app.post("/portfolio", response_model=PaperTradeResponse, status_code=201)
    def add_portfolio_position(request: AddPositionRequest) -> PaperTradeResponse:
        current_services: ApiServices = app.state.services
        meta = _get_stock(request.ticker)
        trade = PaperTrade(
            ticker=meta.ticker,
            entry_price=request.entry_price,
            quantity=request.quantity,
            opened_at=datetime.now(CAIRO_TZ),
        )
        current_services.repository.save_paper_trade(trade)
        return _paper_trade_response(trade)

    @app.patch(
        "/portfolio/{trade_id}/close",
        response_model=PaperTradeResponse,
    )
    def close_portfolio_position(
        trade_id: int,
        request: ClosePositionRequest | None = None,
    ) -> PaperTradeResponse:
        current_services: ApiServices = app.state.services
        trade = next(
            (
                item
                for item in current_services.repository.get_paper_trades()
                if item.id == trade_id
            ),
            None,
        )
        if trade is None:
            raise HTTPException(status_code=404, detail="Paper trade not found")
        exit_price = request.exit_price if request else None
        if exit_price is None:
            prices = _latest_prices(
                current_services.market_data,
                [trade.ticker],
                datetime.now(CAIRO_TZ),
            )
            exit_price = prices.get(trade.ticker)
        if exit_price is None:
            raise HTTPException(
                status_code=503,
                detail=f"No current price available for {trade.ticker}",
            )
        try:
            current_services.portfolio_manager.close_trade(trade, exit_price)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        current_services.repository.save_paper_trade(trade)
        return _paper_trade_response(trade)

    @app.post("/portfolio/import", response_model=list[PaperTradeResponse])
    async def import_portfolio(
        file: Annotated[UploadFile, File()],
    ) -> list[PaperTradeResponse]:
        current_services: ApiServices = app.state.services
        content = await file.read(MAX_PORTFOLIO_IMPORT_BYTES + 1)
        if len(content) > MAX_PORTFOLIO_IMPORT_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Portfolio upload exceeds the 5 MB limit",
            )
        try:
            imported = current_services.excel_adapter.import_file(
                file.filename or "portfolio.csv",
                content,
            )
        except PortfolioRowLimitError as exc:
            raise HTTPException(
                status_code=413,
                detail="Portfolio import exceeds the 1,000-row limit",
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return [_paper_trade_response(trade) for trade in imported]

    @app.get("/portfolio/export")
    def export_portfolio(
        format: Literal["xlsx", "csv"] = Query(default="xlsx"),
    ) -> Response:
        current_services: ApiServices = app.state.services
        open_holdings = [
            trade
            for trade in current_services.repository.get_paper_trades()
            if trade.status == "OPEN"
        ]
        content, media_type, file_name = current_services.excel_adapter.export_file(
            open_holdings,
            format,
        )
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
        )

    return app


def _resolve_range(
    start: datetime | None,
    end: datetime | None,
    default_days: int,
) -> tuple[datetime, datetime]:
    end_value = _aware_cairo(end) if end is not None else datetime.now(CAIRO_TZ)
    start_value = (
        _aware_cairo(start)
        if start is not None
        else end_value - timedelta(days=default_days)
    )
    if start_value > end_value:
        raise HTTPException(status_code=422, detail="start must not be after end")
    return start_value, end_value


def _aware_cairo(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=CAIRO_TZ)
    return value.astimezone(CAIRO_TZ)


def _get_stock(ticker: str) -> StockMeta:
    try:
        return get_stock_meta(ticker.strip().upper())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown EGX ticker") from exc


def _latest_prices(
    provider: IMarketDataProvider,
    tickers: Sequence[str],
    end: datetime,
) -> dict[str, float]:
    prices: dict[str, float] = {}
    for ticker in tickers:
        candles_for_ticker = provider.get_candles(
            ticker,
            "1d",
            end - timedelta(days=14),
            end,
        )
        if candles_for_ticker:
            latest = max(candles_for_ticker, key=lambda candle: candle.timestamp)
            prices[ticker] = latest.close
    return prices


def _candle_response(candle: Candle) -> CandleResponse:
    return CandleResponse(
        ticker=candle.ticker,
        timeframe=candle.timeframe,
        timestamp=candle.timestamp,
        open=candle.open,
        high=candle.high,
        low=candle.low,
        close=candle.close,
        volume=candle.volume,
    )


def _advice_response(advice: PositionAdvice) -> AdviceResponse:
    return AdviceResponse(
        ticker=advice.ticker,
        action_code=advice.action_code,
        gross_pnl_pct=advice.gross_pnl_pct,
        net_pnl_pct=advice.net_pnl_pct,
        nearest_support=advice.nearest_support,
        nearest_resistance=advice.nearest_resistance,
        suggested_trailing_stop=advice.suggested_trailing_stop,
        next_resistance_target=advice.next_resistance_target,
        shariah_status=advice.shariah_status,
        settlement_type=advice.settlement_type,
        warning_banners=advice.warning_banners,
    )


def _backtest_response(
    ticker: str,
    start: datetime,
    end: datetime,
    report: BacktestReport,
) -> BacktestResponse:
    return BacktestResponse(
        ticker=ticker,
        start=start,
        end=end,
        total_trades=report.total_trades,
        win_rate=report.win_rate,
        total_net_return_pct=report.total_net_return_pct,
        max_drawdown_pct=report.max_drawdown_pct,
        sharpe_ratio=report.sharpe_ratio,
        profit_factor=(
            "Infinity"
            if report.profit_factor == float("inf")
            else report.profit_factor
        ),
        trades=[_backtest_trade_response(trade) for trade in report.trades],
    )


def _backtest_trade_response(trade: BacktestTrade) -> BacktestTradeResponse:
    return BacktestTradeResponse(
        ticker=trade.ticker,
        entry_timestamp=trade.entry_timestamp,
        exit_timestamp=trade.exit_timestamp,
        entry_price=trade.entry_price,
        exit_price=trade.exit_price,
        quantity=trade.quantity,
        net_pnl_egp=trade.net_pnl_egp,
        net_return_pct=trade.net_return_pct,
        exit_reason=trade.exit_reason,
    )


def _paper_trade_response(trade: PaperTrade) -> PaperTradeResponse:
    return PaperTradeResponse(
        id=trade.id,
        ticker=trade.ticker,
        entry_price=trade.entry_price,
        quantity=trade.quantity,
        opened_at=trade.opened_at,
        status=trade.status,
        signal_id=trade.signal_id,
        exit_price=trade.exit_price,
        net_pnl_egp=trade.net_pnl_egp,
        net_pnl_pct=trade.net_pnl_pct,
    )


def _portfolio_response(summary: PortfolioSummary) -> PortfolioResponse:
    return PortfolioResponse(
        total_market_value=summary.total_market_value,
        cost_basis=summary.cost_basis,
        net_pnl_egp=summary.net_pnl_egp,
        net_pnl_pct=summary.net_pnl_pct,
        shariah_breakdown=summary.shariah_breakdown,
        sector_allocation=summary.sector_allocation,
        concentration_warnings=list(summary.concentration_warnings),
        holdings=[
            PortfolioHoldingResponse(
                ticker=holding.ticker,
                name_ar=get_stock_meta(holding.ticker).name_ar or holding.ticker,
                name_en=get_stock_meta(holding.ticker).name_en or holding.ticker,
                quantity=holding.quantity,
                entry_price=holding.entry_price,
                current_price=holding.current_price,
                market_value=holding.market_value,
                cost_basis=holding.cost_basis,
                net_pnl_egp=holding.net_pnl_egp,
                net_pnl_pct=holding.net_pnl_pct,
                sector=holding.sector,
                shariah_status=holding.shariah_status,
                trade_id=holding.trade_id,
            )
            for holding in summary.holdings
        ],
    )


app = create_app()
