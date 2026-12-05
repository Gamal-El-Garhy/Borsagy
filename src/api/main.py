import logging
import os
import smtplib
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from typing import Annotated, Any, Literal, cast
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from starlette.requests import Request

from ..adapters.data.composite_provider import CompositeMarketDataProvider
from ..adapters.data.egx_flows_adapter import EGXFlowsAdapter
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
from ..auth.service import (
    AuthConfigurationError,
    AuthenticationError,
    AuthService,
    DuplicateEmailError,
    InvalidCredentialsError,
    InvalidPasswordResetTokenError,
    SessionInvalidatedError,
)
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
    StarredStock,
    StockMeta,
    TechnicalSignal,
    User,
)
from ..domain.ports import (
    IMarketDataProvider,
    INewsProvider,
    IPaperTradeRepository,
    IStarredRepository,
    IUserRepository,
)
from ..domain.watchlist import (
    ALL_STOCKS,
    EGX30_TICKERS,
    filter_stocks,
    get_stock_meta,
)
from ..pipeline.batch_scanner import BatchScanner
from ..pipeline.runner import PipelineRunner
from ..portfolio.manager import PortfolioManager, PortfolioSummary
from ..strategies.engine import StrategyEngine
from ..strategies.higher_close_volume import HigherCloseVolumeStrategy
from ..strategies.swing_retest import SwingRetestStrategy
from .ttl_cache import TTLCache

CAIRO_TZ = ZoneInfo("Africa/Cairo")
MAX_TRACKED_RATE_LIMIT_CLIENTS = 5000
RATE_LIMIT_CLEANUP_INTERVAL_SECONDS = 60.0
MAX_PORTFOLIO_IMPORT_BYTES = 5 * 1024 * 1024
INDICES_SUMMARY_TIMEOUT_SECONDS = 5.0
PASSWORD_RESET_SUCCESS_MESSAGE = (
    "If the account exists, password reset instructions have been sent."
)
IndexName = Literal["EGX30", "EGX70", "EGX33", "EGX100"]


def _send_password_reset_email(email: str, token: str) -> None:
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_username = os.getenv("SMTP_USERNAME", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv("SMTP_FROM", "noreply@borsagy.local").strip()
    frontend_url = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/")
    reset_url = f"{frontend_url}/login?{urlencode({'reset_token': token})}"
    message = EmailMessage()
    message["Subject"] = "Reset your Borsagy password"
    message["From"] = sender
    message["To"] = email
    message.set_content(
        "Use this link within 15 minutes to reset your Borsagy password:\n\n"
        f"{reset_url}\n"
    )
    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as smtp:
        smtp.starttls()
        if smtp_username:
            if not smtp_password:
                raise ValueError("SMTP_PASSWORD is required when SMTP_USERNAME is set")
            smtp.login(smtp_username, smtp_password)
        smtp.send_message(message)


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
    flows_adapter: EGXFlowsAdapter = field(default_factory=EGXFlowsAdapter)
    user_repository: IUserRepository | None = None
    starred_repository: IStarredRepository | None = None
    auth_service: AuthService | None = None


@dataclass(frozen=True)
class CachedResponse:
    status_code: int
    headers: tuple[tuple[str, str], ...]
    content: bytes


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


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=4096)
    new_password: str = Field(min_length=8, max_length=128)


class AuthUserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: AuthUserResponse


class StarredStockResponse(BaseModel):
    ticker: str
    name_ar: str
    name_en: str


class StarredScanResponse(StarredStockResponse):
    current_price_egp: float | None
    daily_change_pct: float | None
    status: SignalDirection


class IndexBreadthResponse(BaseModel):
    index: IndexName
    advancers: int
    decliners: int
    unchanged: int
    total: int


class IndicesSummaryResponse(BaseModel):
    generated_at: datetime
    indices: list[IndexBreadthResponse]
    flows: dict[str, object]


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
        flows_adapter=EGXFlowsAdapter(),
        user_repository=repository,
        starred_repository=repository,
    )


def create_app(services: ApiServices | None = None) -> FastAPI:
    app = FastAPI(title="Borsagy API", version="1.0.0")
    app.state.services = services or build_services()
    current_services: ApiServices = app.state.services
    user_repository = current_services.user_repository
    if user_repository is None and isinstance(current_services.repository, IUserRepository):
        user_repository = current_services.repository
    starred_repository = current_services.starred_repository
    if starred_repository is None and isinstance(
        current_services.repository,
        IStarredRepository,
    ):
        starred_repository = current_services.repository
    auth_service = current_services.auth_service
    if auth_service is None and user_repository is not None:
        auth_service = AuthService(user_repository)
    app.state.auth_service = auth_service
    app.state.user_repository = user_repository
    app.state.starred_repository = starred_repository
    bearer_scheme = HTTPBearer(auto_error=False)
    response_cache = TTLCache(ttl_seconds=180.0)
    allowed_origins = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ALLOWED_ORIGINS",
            (
                "http://localhost:8501,http://127.0.0.1:8501,"
                "http://localhost:3000,http://127.0.0.1:3000"
            ),
        ).split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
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
        cacheable = (
            request.method == "GET"
            and request.url.path in {"/scan", "/chart-data", "/indices/summary"}
        )
        cache_user_id: int | str = "anon"
        if cacheable:
            authorization = request.headers.get("authorization", "")
            scheme, separator, credentials = authorization.partition(" ")
            current_auth_service: AuthService | None = app.state.auth_service
            if (
                separator
                and scheme.casefold() == "bearer"
                and credentials.strip()
                and current_auth_service is not None
            ):
                try:
                    user = current_auth_service.authenticate(credentials.strip())
                except (AuthConfigurationError, AuthenticationError):
                    cache_user_id = "anon"
                else:
                    if user.id is not None:
                        cache_user_id = user.id
        cache_key = (
            request.url.path,
            cache_user_id,
            request.headers.get("origin", ""),
            tuple(
                sorted(
                    (key, value)
                    for key, value in request.query_params.multi_items()
                    if key != "refresh"
                )
            ),
        )
        refresh = request.query_params.get("refresh", "").casefold() == "true"
        if cacheable and not refresh:
            cached = response_cache.get(cache_key)
            if isinstance(cached, CachedResponse):
                return Response(
                    content=cached.content,
                    status_code=cached.status_code,
                    headers=dict(cached.headers),
                )

        response = await call_next(request)
        if cacheable and response.status_code == 200:
            body_iterator = getattr(response, "body_iterator", None)
            if body_iterator is not None:
                body = b"".join(
                    [
                        chunk
                        async for chunk in cast(
                            AsyncIterator[bytes],
                            body_iterator,
                        )
                    ]
                )
            else:
                response_body = getattr(response, "body", b"")
                body = (
                    response_body
                    if isinstance(response_body, bytes)
                    else bytes(response_body)
                )
            headers = tuple(
                (key, value)
                for key, value in response.headers.items()
                if key.casefold() not in {"content-length", "transfer-encoding"}
            )
            response_cache.set(
                cache_key,
                CachedResponse(response.status_code, headers, body),
            )
            return Response(
                content=body,
                status_code=response.status_code,
                headers=dict(headers),
            )
        return response

    def require_auth_service() -> AuthService:
        current_auth_service: AuthService | None = app.state.auth_service
        if current_auth_service is None:
            raise HTTPException(
                status_code=503,
                detail="Authentication storage is unavailable",
            )
        return current_auth_service

    def require_starred_repository() -> IStarredRepository:
        current_repository: IStarredRepository | None = app.state.starred_repository
        if current_repository is None:
            raise HTTPException(
                status_code=503,
                detail="Starred watchlist storage is unavailable",
            )
        return current_repository

    def require_user(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(bearer_scheme),
        ],
    ) -> User:
        if credentials is None:
            raise HTTPException(
                status_code=401,
                detail="Bearer token required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        service = require_auth_service()
        try:
            return service.authenticate(credentials.credentials)
        except AuthConfigurationError as exc:
            raise HTTPException(
                status_code=503,
                detail="Authentication is not configured",
            ) from exc
        except SessionInvalidatedError as exc:
            raise HTTPException(
                status_code=401,
                detail="Session invalidated: max 2 devices reached",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        except AuthenticationError as exc:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    def require_user_id(user: User) -> int:
        if user.id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user.id

    @app.post(
        "/auth/register",
        response_model=AuthUserResponse,
        status_code=201,
    )
    def register(request: RegisterRequest) -> AuthUserResponse:
        try:
            user = require_auth_service().register(
                request.email,
                request.password,
                request.full_name,
            )
        except DuplicateEmailError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _auth_user_response(user)

    @app.post("/auth/login", response_model=LoginResponse)
    def login(request: LoginRequest) -> LoginResponse:
        try:
            user, token = require_auth_service().login(
                request.email,
                request.password,
            )
        except AuthConfigurationError as exc:
            raise HTTPException(
                status_code=503,
                detail="Authentication is not configured",
            ) from exc
        except InvalidCredentialsError as exc:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        return LoginResponse(
            access_token=token,
            user=_auth_user_response(user),
        )

    @app.post("/auth/forgot-password", status_code=202)
    def forgot_password(request: ForgotPasswordRequest) -> dict[str, str]:
        smtp_host = os.getenv("SMTP_HOST", "").strip()
        app_environment = os.getenv("APP_ENV", "production").casefold()
        if not smtp_host and app_environment in {"prod", "production"}:
            raise HTTPException(
                status_code=503,
                detail="Password reset delivery is not configured",
            )
        try:
            token = require_auth_service().create_password_reset_token(request.email)
        except AuthConfigurationError as exc:
            raise HTTPException(
                status_code=503,
                detail="Authentication is not configured",
            ) from exc
        if token is not None:
            if smtp_host:
                try:
                    _send_password_reset_email(request.email, token)
                except (OSError, smtplib.SMTPException, ValueError) as exc:
                    logging.getLogger(__name__).exception(
                        "Password reset email delivery failed"
                    )
                    raise HTTPException(
                        status_code=503,
                        detail="Password reset delivery is temporarily unavailable",
                    ) from exc
            else:
                logging.getLogger(__name__).warning(
                    "Local development password reset token: %s", token
                )
        return {"message": PASSWORD_RESET_SUCCESS_MESSAGE}

    @app.post("/auth/reset-password")
    def reset_password(request: ResetPasswordRequest) -> dict[str, str]:
        try:
            require_auth_service().reset_password(
                request.token,
                request.new_password,
            )
        except AuthConfigurationError as exc:
            raise HTTPException(
                status_code=503,
                detail="Authentication is not configured",
            ) from exc
        except InvalidPasswordResetTokenError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid or expired reset token",
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"message": "Password updated"}

    @app.post("/auth/logout")
    def logout(user: Annotated[User, Depends(require_user)]) -> dict[str, str]:
        require_auth_service().logout(user)
        return {"status": "logged out"}

    @app.get("/auth/me", response_model=AuthUserResponse)
    def auth_me(user: Annotated[User, Depends(require_user)]) -> AuthUserResponse:
        return _auth_user_response(user)

    @app.get(
        "/watchlist/starred",
        response_model=list[StarredStockResponse],
    )
    def get_starred(
        user: Annotated[User, Depends(require_user)],
    ) -> list[StarredStockResponse]:
        user_id = require_user_id(user)
        return [
            _starred_stock_response(stock)
            for stock in require_starred_repository().get_starred_stocks(user_id)
        ]

    @app.post(
        "/watchlist/starred/{ticker}",
        response_model=StarredStockResponse,
        status_code=201,
    )
    def add_starred(
        ticker: str,
        user: Annotated[User, Depends(require_user)],
    ) -> StarredStockResponse:
        user_id = require_user_id(user)
        meta = _get_stock(ticker)
        stock = require_starred_repository().add_starred_stock(user_id, meta.ticker)
        return _starred_stock_response(stock)

    @app.delete("/watchlist/starred/{ticker}", status_code=204)
    def delete_starred(
        ticker: str,
        user: Annotated[User, Depends(require_user)],
    ) -> Response:
        user_id = require_user_id(user)
        meta = _get_stock(ticker)
        require_starred_repository().remove_starred_stock(user_id, meta.ticker)
        return Response(status_code=204)

    @app.get(
        "/watchlist/starred/scan",
        response_model=list[StarredScanResponse],
    )
    def scan_starred(
        user: Annotated[User, Depends(require_user)],
    ) -> list[StarredScanResponse]:
        user_id = require_user_id(user)
        current_services: ApiServices = app.state.services
        starred = list(require_starred_repository().get_starred_stocks(user_id))
        if not starred:
            return []
        stocks_by_ticker = {
            stock.ticker: _get_stock(stock.ticker)
            for stock in starred
        }
        tickers = list(stocks_by_ticker)
        start_value, end_value = _resolve_range(None, None, 365)
        alerts = current_services.news_provider.fetch(tickers, end_value)

        def evaluate_ticker(
            ticker: str,
        ) -> tuple[list[Candle], TechnicalSignal]:
            candles_for_ticker = list(
                current_services.market_data.get_candles(
                    ticker,
                    "1d",
                    start_value,
                    end_value,
                )
            )
            signal = current_services.strategy_engine.evaluate(candles_for_ticker)
            if not signal.ticker:
                signal = TechnicalSignal(
                    ticker,
                    SignalDirection.HOLD,
                    0.0,
                    "No candles available",
                )
            return candles_for_ticker, signal

        scan_results = BatchScanner(evaluate_ticker, max_workers=8).scan(tickers)
        responses: list[StarredScanResponse] = []
        for ticker in tickers:
            evaluation = scan_results["results"].get(ticker)
            stock = stocks_by_ticker[ticker]
            if evaluation is None:
                responses.append(
                    StarredScanResponse(
                        ticker=ticker,
                        name_ar=stock.name_ar or ticker,
                        name_en=stock.name_en or ticker,
                        current_price_egp=None,
                        daily_change_pct=None,
                        status=SignalDirection.HOLD,
                    )
                )
                continue
            candles_for_ticker, signal = evaluation
            alert = next(
                (item for item in alerts if item.ticker == ticker),
                None,
            )
            decision = current_services.pipeline_runner.run(
                current_services.pipeline_runner.create_context(
                    candles_for_ticker,
                    stock,
                    signal,
                    alert,
                )
            ).to_final_decision()
            ordered_candles = sorted(
                candles_for_ticker,
                key=lambda candle: candle.timestamp,
            )
            current_price = (
                ordered_candles[-1].close if ordered_candles else None
            )
            daily_change_pct = None
            if len(ordered_candles) > 1:
                prior_close = ordered_candles[-2].close
                if prior_close > 0:
                    daily_change_pct = (
                        (ordered_candles[-1].close - prior_close)
                        / prior_close
                        * 100.0
                    )
            responses.append(
                StarredScanResponse(
                    ticker=ticker,
                    name_ar=stock.name_ar or ticker,
                    name_en=stock.name_en or ticker,
                    current_price_egp=current_price,
                    daily_change_pct=daily_change_pct,
                    status=decision.direction,
                )
            )
        return responses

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
        refresh: bool = False,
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

    @app.get("/indices/summary", response_model=IndicesSummaryResponse)
    def indices_summary(refresh: bool = False) -> IndicesSummaryResponse:
        indices: tuple[IndexName, ...] = ("EGX30", "EGX70", "EGX33", "EGX100")
        current_services: ApiServices = app.state.services
        executor = ThreadPoolExecutor(
            max_workers=len(indices) + 1,
            thread_name_prefix="indices-summary",
        )
        index_futures: dict[Future[list[ScanResponse]], IndexName] = {
            executor.submit(scan, index=index): index for index in indices
        }
        flows_future = executor.submit(current_services.flows_adapter.fetch)
        futures: list[Future[Any]] = [*index_futures.keys(), flows_future]
        done, pending = wait(futures, timeout=INDICES_SUMMARY_TIMEOUT_SECONDS)
        breadth_by_index: dict[IndexName, IndexBreadthResponse] = {}
        for future, index in index_futures.items():
            if future not in done:
                logging.getLogger(__name__).warning(
                    "Index summary scan timed out for %s", index
                )
                continue
            try:
                index_results = future.result()
            except Exception:
                logging.getLogger(__name__).exception(
                    "Index summary scan failed for %s", index
                )
                continue
            breadth_by_index[index] = IndexBreadthResponse(
                index=index,
                advancers=sum(
                    result.direction == SignalDirection.BUY
                    for result in index_results
                ),
                decliners=sum(
                    result.direction == SignalDirection.SELL
                    for result in index_results
                ),
                unchanged=sum(
                    result.direction == SignalDirection.HOLD
                    for result in index_results
                ),
                total=len(index_results),
            )
        if flows_future in done:
            try:
                flows = flows_future.result()
            except Exception:
                logging.getLogger(__name__).exception(
                    "EGX investor flows summary failed"
                )
                flows = {
                    "available": False,
                    "message": EGXFlowsAdapter.UNAVAILABLE_MESSAGE,
                }
        else:
            logging.getLogger(__name__).warning(
                "EGX investor flows summary timed out"
            )
            flows = {
                "available": False,
                "message": EGXFlowsAdapter.UNAVAILABLE_MESSAGE,
            }
        for future in pending:
            future.cancel()
        executor.shutdown(wait=False, cancel_futures=True)
        return IndicesSummaryResponse(
            generated_at=datetime.now(CAIRO_TZ),
            indices=[
                breadth_by_index[index]
                for index in indices
                if index in breadth_by_index
            ],
            flows=flows,
        )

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
        refresh: bool = False,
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
        benchmark_results = BatchScanner(
            evaluator=lambda benchmark_ticker: list(
                current_services.market_data.get_candles(
                    benchmark_ticker,
                    timeframe,
                    start_value,
                    end_value,
                )
            ),
            max_workers=8,
        ).scan(EGX30_TICKERS)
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
            "rsi_14": _rsi_series(candles_for_chart),
            "egx30_relative": _egx30_relative_series(
                candles_for_chart,
                benchmark_results["results"],
                timeframe,
            ),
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
    def portfolio(
        user: Annotated[User, Depends(require_user)],
    ) -> PortfolioResponse:
        current_services: ApiServices = app.state.services
        trades = list(
            current_services.repository.get_user_paper_trades(require_user_id(user))
        )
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
    def add_portfolio_position(
        request: AddPositionRequest,
        user: Annotated[User, Depends(require_user)],
    ) -> PaperTradeResponse:
        current_services: ApiServices = app.state.services
        meta = _get_stock(request.ticker)
        trade = PaperTrade(
            ticker=meta.ticker,
            entry_price=request.entry_price,
            quantity=request.quantity,
            opened_at=datetime.now(CAIRO_TZ),
            user_id=require_user_id(user),
        )
        current_services.repository.save_paper_trade(trade)
        return _paper_trade_response(trade)

    @app.patch(
        "/portfolio/{trade_id}/close",
        response_model=PaperTradeResponse,
    )
    def close_portfolio_position(
        trade_id: int,
        user: Annotated[User, Depends(require_user)],
        request: ClosePositionRequest | None = None,
    ) -> PaperTradeResponse:
        current_services: ApiServices = app.state.services
        trade = next(
            (
                item
                for item in current_services.repository.get_user_paper_trades(
                    require_user_id(user)
                )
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
        user: Annotated[User, Depends(require_user)],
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
                user_id=require_user_id(user),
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
        user: Annotated[User, Depends(require_user)],
        format: Literal["xlsx", "csv"] = Query(default="xlsx"),
    ) -> Response:
        current_services: ApiServices = app.state.services
        open_holdings = [
            trade
            for trade in current_services.repository.get_user_paper_trades(
                require_user_id(user)
            )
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


def _rsi_series(
    candles: Sequence[Candle],
    period: int = 14,
) -> list[dict[str, datetime | float | None]]:
    values: list[float | None] = [None] * len(candles)
    if len(candles) > period:
        changes = [
            candles[index].close - candles[index - 1].close
            for index in range(1, len(candles))
        ]
        gains = [max(change, 0.0) for change in changes]
        losses = [max(-change, 0.0) for change in changes]
        average_gain = sum(gains[:period]) / period
        average_loss = sum(losses[:period]) / period
        values[period] = _rsi_value(average_gain, average_loss)
        for index in range(period + 1, len(candles)):
            average_gain = (
                average_gain * (period - 1) + gains[index - 1]
            ) / period
            average_loss = (
                average_loss * (period - 1) + losses[index - 1]
            ) / period
            values[index] = _rsi_value(average_gain, average_loss)
    return [
        {"timestamp": candle.timestamp, "value": value}
        for candle, value in zip(candles, values, strict=True)
    ]


def _rsi_value(average_gain: float, average_loss: float) -> float:
    if average_gain == 0 and average_loss == 0:
        return 50.0
    if average_loss == 0:
        return 100.0
    if average_gain == 0:
        return 0.0
    relative_strength = average_gain / average_loss
    return 100.0 - 100.0 / (1.0 + relative_strength)


def _egx30_relative_series(
    candles: Sequence[Candle],
    benchmark_candles: dict[str, Sequence[Candle]],
    timeframe: str,
) -> list[dict[str, datetime | float | None]]:
    benchmark_returns: dict[date | datetime, list[float]] = {}
    for history in benchmark_candles.values():
        ordered = sorted(history, key=lambda candle: candle.timestamp)
        valid = [candle for candle in ordered if candle.close > 0]
        if not valid:
            continue
        initial_price = valid[0].close
        for candle in valid:
            key = _chart_period_key(candle.timestamp, timeframe)
            benchmark_returns.setdefault(key, []).append(
                (candle.close / initial_price - 1.0) * 100.0
            )

    if not candles or candles[0].close <= 0:
        return [
            {"timestamp": candle.timestamp, "relative_pct": None}
            for candle in candles
        ]

    initial_price = candles[0].close
    relative: list[dict[str, datetime | float | None]] = []
    for candle in candles:
        returns = benchmark_returns.get(
            _chart_period_key(candle.timestamp, timeframe),
            [],
        )
        benchmark_return = sum(returns) / len(returns) if returns else None
        relative_pct = (
            (candle.close / initial_price - 1.0) * 100.0 - benchmark_return
            if benchmark_return is not None
            else None
        )
        relative.append(
            {"timestamp": candle.timestamp, "relative_pct": relative_pct}
        )
    return relative


def _chart_period_key(timestamp: datetime, timeframe: str) -> date | datetime:
    return timestamp.date() if timeframe == "1d" else timestamp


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


def _auth_user_response(user: User) -> AuthUserResponse:
    if user.id is None:
        raise ValueError("Persisted users must have an identifier")
    return AuthUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
    )


def _starred_stock_response(stock: StarredStock) -> StarredStockResponse:
    meta = get_stock_meta(stock.ticker)
    return StarredStockResponse(
        ticker=meta.ticker,
        name_ar=meta.name_ar or meta.ticker,
        name_en=meta.name_en or meta.ticker,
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
