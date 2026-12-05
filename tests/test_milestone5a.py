import re
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import httpx
import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

import src.api.main as api_module
from src.adapters.data.egx_flows_adapter import EGXFlowsAdapter
from src.adapters.data.egx_indices_adapter import EGXIndicesAdapter
from src.adapters.data.excel_portfolio import ExcelPortfolioAdapter
from src.adapters.persistence.sqlalchemy_repo import SqlAlchemyRepository
from src.advisor.position_advisor import PositionAdvisor
from src.api.main import ApiServices, create_app
from src.backtesting.engine import BacktestEngine
from src.domain.models import (
    Candle,
    GeopoliticalAlert,
    SettlementType,
    SignalDirection,
    TechnicalSignal,
)
from src.domain.ports import IMarketDataProvider, INewsProvider, ISignalStrategy
from src.domain.watchlist import EGX70_TICKERS, STARTER_STOCKS, filter_stocks
from src.pipeline.runner import PipelineRunner
from src.portfolio.manager import PortfolioManager
from src.strategies.engine import StrategyEngine


class FixtureMarketDataProvider(IMarketDataProvider):
    def __init__(self) -> None:
        self.calls = 0

    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> Sequence[Candle]:
        self.calls += 1
        now = end
        candles = [
            Candle(
                ticker=ticker,
                timestamp=now - timedelta(days=19 - index),
                timeframe=timeframe,
                open=100 + index,
                high=102 + index,
                low=99 + index,
                close=100 + index,
                volume=10000,
            )
            for index in range(20)
        ]
        return [candle for candle in candles if start <= candle.timestamp <= end]


class FixtureNewsProvider(INewsProvider):
    def fetch(
        self,
        topics: Sequence[str],
        as_of: datetime,
    ) -> Sequence[GeopoliticalAlert]:
        return []


class AlwaysBuyStrategy(ISignalStrategy):
    def evaluate(self, context) -> TechnicalSignal:
        ticker = context[-1].ticker if context else ""
        direction = SignalDirection.BUY if context else SignalDirection.HOLD
        return TechnicalSignal(ticker, direction, 0.9, "test")


class RecordingIndicesAdapter:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def fetch(self, index: str) -> tuple[str, ...]:
        self.calls.append(index)
        return ("DYNX.CA", "TMGH.CA", "DYNX.CA") if index == "EGX70" else ()


class RecordingFlowsAdapter(EGXFlowsAdapter):
    def __init__(self) -> None:
        self.calls = 0

    def fetch(self) -> dict[str, object]:
        self.calls += 1
        return {"available": True, "investor_types": {}, "nationality": {}}


def build_services():
    repository = SqlAlchemyRepository("sqlite:///:memory:")
    market_data = FixtureMarketDataProvider()
    strategy_engine = StrategyEngine([AlwaysBuyStrategy()])
    flows_adapter = RecordingFlowsAdapter()
    services = ApiServices(
        repository=repository,
        market_data=market_data,
        news_provider=FixtureNewsProvider(),
        strategy_engine=strategy_engine,
        pipeline_runner=PipelineRunner(),
        advisor=PositionAdvisor(),
        backtest_engine=BacktestEngine(strategy_engine),
        portfolio_manager=PortfolioManager(),
        excel_adapter=ExcelPortfolioAdapter(repository),
        settlement_types={
            stock.ticker: SettlementType.T2 for stock in STARTER_STOCKS
        },
        indices_adapter=RecordingIndicesAdapter(),  # type: ignore[arg-type]
        flows_adapter=flows_adapter,
    )
    return services, market_data, flows_adapter


def test_auth_allows_two_sessions_then_evicts_oldest_and_isolates_portfolios(
    monkeypatch,
):
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    try:
        registered = client.post(
            "/auth/register",
            json={
                "email": "investor@example.com",
                "password": "secure-password-1",
                "full_name": "Test Investor",
            },
        )
        assert registered.status_code == 201
        assert "password_hash" not in registered.json()

        first_login = client.post(
            "/auth/login",
            json={
                "email": "investor@example.com",
                "password": "secure-password-1",
            },
        )
        first_token = first_login.json()["access_token"]
        first_headers = {"Authorization": f"Bearer {first_token}"}
        holding = client.post(
            "/portfolio",
            headers=first_headers,
            json={"ticker": "TMGH.CA", "quantity": 2, "entry_price": 105},
        )
        assert holding.status_code == 201

        second_login = client.post(
            "/auth/login",
            json={
                "email": "investor@example.com",
                "password": "secure-password-1",
            },
        )
        second_token = second_login.json()["access_token"]
        second_headers = {"Authorization": f"Bearer {second_token}"}

        assert client.get("/auth/me", headers=first_headers).status_code == 200
        assert client.get("/auth/me", headers=second_headers).status_code == 200

        third_login = client.post(
            "/auth/login",
            json={
                "email": "investor@example.com",
                "password": "secure-password-1",
            },
        )
        third_token = third_login.json()["access_token"]
        third_headers = {"Authorization": f"Bearer {third_token}"}

        invalidated = client.get("/auth/me", headers=first_headers)
        assert invalidated.status_code == 401
        assert invalidated.json()["detail"] == (
            "Session invalidated: max 2 devices reached"
        )
        assert client.get("/auth/me", headers=second_headers).status_code == 200
        assert client.get("/auth/me", headers=third_headers).status_code == 200

        client.post(
            "/auth/register",
            json={
                "email": "other@example.com",
                "password": "secure-password-3",
                "full_name": "Other Investor",
            },
        )
        other_token = client.post(
            "/auth/login",
            json={"email": "other@example.com", "password": "secure-password-3"},
        ).json()["access_token"]
        other_headers = {"Authorization": f"Bearer {other_token}"}
        assert client.get("/portfolio", headers=second_headers).json()["holdings"]
        assert client.get("/portfolio", headers=other_headers).json()["holdings"] == []
        assert client.get("/portfolio").status_code == 401

        assert client.post("/auth/logout", headers=second_headers).status_code == 200
        assert client.get("/auth/me", headers=second_headers).status_code == 401
        assert client.get("/auth/me", headers=third_headers).status_code == 200
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_password_reset_updates_password_revokes_sessions_and_rejects_bad_tokens(
    monkeypatch,
    caplog,
):
    secret = "unit-test-secret-key-at-least-32-bytes"
    monkeypatch.setenv("JWT_SECRET_KEY", secret)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    try:
        registered = client.post(
            "/auth/register",
            json={
                "email": "reset@example.com",
                "password": "original-password",
                "full_name": "Reset User",
            },
        )
        assert registered.status_code == 201
        user_id = registered.json()["id"]
        login = client.post(
            "/auth/login",
            json={
                "email": "reset@example.com",
                "password": "original-password",
            },
        )
        old_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        forgot = client.post(
            "/auth/forgot-password",
            json={"email": "reset@example.com"},
        )
        assert forgot.status_code == 202
        assert "token" not in forgot.text.casefold()
        token_match = re.search(
            r"Local development password reset token: (\S+)",
            caplog.text,
        )
        assert token_match is not None
        reset_token = token_match.group(1)

        reset = client.post(
            "/auth/reset-password",
            json={
                "token": reset_token,
                "new_password": "updated-password",
            },
        )
        assert reset.status_code == 200
        assert client.get("/auth/me", headers=old_headers).status_code == 401
        assert client.post(
            "/auth/login",
            json={
                "email": "reset@example.com",
                "password": "original-password",
            },
        ).status_code == 401
        assert client.post(
            "/auth/login",
            json={
                "email": "reset@example.com",
                "password": "updated-password",
            },
        ).status_code == 200

        now = datetime.now(UTC)
        expired_token = jwt.encode(
            {
                "sub": str(user_id),
                "purpose": "password_reset",
                "iat": now - timedelta(minutes=16),
                "exp": now - timedelta(minutes=1),
            },
            secret,
            algorithm="HS256",
        )
        expired_response = client.post(
            "/auth/reset-password",
            json={
                "token": expired_token,
                "new_password": "another-password",
            },
        )
        invalid_response = client.post(
            "/auth/reset-password",
            json={
                "token": "not-a-valid-token",
                "new_password": "another-password",
            },
        )
        assert expired_response.status_code == 400
        assert invalid_response.status_code == 400
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_forgot_password_sends_link_through_configured_smtp(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "2525")
    monkeypatch.setenv("SMTP_USERNAME", "")
    monkeypatch.setenv("SMTP_PASSWORD", "")
    monkeypatch.setenv("FRONTEND_BASE_URL", "https://borsagy.example.test")
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    sent_messages = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("smtp.example.test", 2525, 10)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def starttls(self):
            return None

        def send_message(self, message):
            sent_messages.append(message)

    monkeypatch.setattr(api_module.smtplib, "SMTP", FakeSMTP)
    try:
        assert client.post(
            "/auth/register",
            json={
                "email": "mail-reset@example.com",
                "password": "original-password",
                "full_name": "Mail User",
            },
        ).status_code == 201
        response = client.post(
            "/auth/forgot-password",
            json={"email": "mail-reset@example.com"},
        )
        assert response.status_code == 202
        assert "reset_token" not in response.text
        assert len(sent_messages) == 1
        assert "https://borsagy.example.test/login?reset_token=" in (
            sent_messages[0].get_content()
        )
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_starred_watchlist_crud_and_scan(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    try:
        client.post(
            "/auth/register",
            json={
                "email": "stars@example.com",
                "password": "secure-password-2",
                "full_name": "Star User",
            },
        )
        token = client.post(
            "/auth/login",
            json={"email": "stars@example.com", "password": "secure-password-2"},
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        added = client.post("/watchlist/starred/tmgh.ca", headers=headers)
        assert added.status_code == 201
        assert added.json()["ticker"] == "TMGH.CA"
        assert client.get("/watchlist/starred", headers=headers).json()[0]["ticker"] == (
            "TMGH.CA"
        )
        scan = client.get("/watchlist/starred/scan", headers=headers)
        assert scan.status_code == 200
        assert scan.json() == [
            {
                "ticker": "TMGH.CA",
                "name_ar": "مجموعة طلعت مصطفى القابضة",
                "name_en": "Talaat Moustafa Group Holding",
                "current_price_egp": 119.0,
                "daily_change_pct": 0.847457627118644,
                "status": "BUY",
            }
        ]

        deleted = client.delete("/watchlist/starred/TMGH.CA", headers=headers)
        assert deleted.status_code == 204
        assert client.get("/watchlist/starred", headers=headers).json() == []
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_egx70_filter_calls_dynamic_adapter_and_keeps_local_catalog():
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    try:
        assert "TMGH.CA" in {stock.ticker for stock in filter_stocks("EGX70")}
        response = client.get("/stocks", params={"index": "EGX70"})
        assert response.status_code == 200
        tickers = {stock["ticker"] for stock in response.json()}
        assert "DYNX.CA" in tickers
        assert set(EGX70_TICKERS).issubset(tickers)
        response_tickers = [stock["ticker"] for stock in response.json()]
        assert len(response_tickers) == len(set(response_tickers))
        assert response_tickers.count("TMGH.CA") == 1
        assert response_tickers.count("DYNX.CA") == 1
        assert services.indices_adapter.calls == ["EGX70"]  # type: ignore[attr-defined]
        assert EGXIndicesAdapter.OFFICIAL_URLS["EGX70"] == (
            "https://www.egx.com.eg/en/currentindexconstituntes.aspx?type=16&nav=16"
        )
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_existing_paper_trade_table_is_migrated_for_user_scoping(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'legacy.sqlite'}"
    legacy_engine = create_engine(database_url)
    with legacy_engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE stocks (ticker VARCHAR(32) PRIMARY KEY, "
            "sector VARCHAR(128) NOT NULL, shariah_status VARCHAR(32) NOT NULL, "
            "settlement_type VARCHAR(8) NOT NULL, min_bound FLOAT, max_bound FLOAT)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE paper_trades (id INTEGER PRIMARY KEY, "
            "ticker VARCHAR(32) NOT NULL, signal_id INTEGER, "
            "entry_price FLOAT NOT NULL, quantity FLOAT NOT NULL, "
            "opened_at DATETIME NOT NULL, status VARCHAR(8) NOT NULL, "
            "exit_price FLOAT, net_pnl_egp FLOAT, net_pnl_pct FLOAT)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, "
            "email VARCHAR(254) NOT NULL UNIQUE, "
            "password_hash VARCHAR(128) NOT NULL, "
            "full_name VARCHAR(128) NOT NULL, role VARCHAR(32) NOT NULL, "
            "active_session_id VARCHAR(36), created_at DATETIME NOT NULL)"
        )
        connection.exec_driver_sql(
            "INSERT INTO users (id, email, password_hash, full_name, role, "
            "active_session_id, created_at) VALUES "
            "(1, 'legacy@example.com', 'hash', 'Legacy User', 'user', "
            "'legacy-session', '2026-12-05 12:00:00')"
        )
    legacy_engine.dispose()

    repository = SqlAlchemyRepository(database_url)
    try:
        columns = {
            column["name"]
            for column in inspect(repository.engine).get_columns("paper_trades")
        }
        assert "user_id" in columns
        foreign_keys = inspect(repository.engine).get_foreign_keys("paper_trades")
        assert any(
            foreign_key["referred_table"] == "users"
            for foreign_key in foreign_keys
        )
        user_columns = {
            column["name"]
            for column in inspect(repository.engine).get_columns("users")
        }
        assert "active_sessions" in user_columns
        legacy_user = repository.get_user_by_email("legacy@example.com")
        assert legacy_user is not None
        assert legacy_user.active_sessions == ("legacy-session",)
        repository.set_active_sessions(
            1,
            ("legacy-session", "second-session"),
        )
        updated_user = repository.get_user_by_id(1)
        assert updated_user is not None
        assert updated_user.active_sessions == (
            "legacy-session",
            "second-session",
        )
    finally:
        repository.close()


def test_egx_flows_adapter_parses_values_and_fails_closed():
    html = """
    <table>
      <tr><th>Investor Type</th><th>Buy EGP</th><th>Sell EGP</th><th>Net EGP</th></tr>
      <tr><td>Institutions</td><td>100</td><td>70</td><td>30</td></tr>
      <tr><td>Individuals</td><td>80</td><td>90</td><td>-10</td></tr>
      <tr><td>Egyptians</td><td>120</td><td>100</td><td>20</td></tr>
      <tr><td>Arabs</td><td>30</td><td>40</td><td>-10</td></tr>
      <tr><td>Foreigners</td><td>30</td><td>20</td><td>10</td></tr>
    </table>
    """

    def successful_response(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=html, request=request)

    with httpx.Client(transport=httpx.MockTransport(successful_response)) as client:
        parsed = EGXFlowsAdapter(client=client).fetch()
    assert parsed["available"] is True
    assert parsed["investor_types"]["institutions"]["net"] == 30  # type: ignore[index]
    assert parsed["nationality"]["foreigners"]["net"] == 10  # type: ignore[index]

    def unavailable_response(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    with httpx.Client(transport=httpx.MockTransport(unavailable_response)) as client:
        unavailable = EGXFlowsAdapter(client=client).fetch()
    assert unavailable == {
        "available": False,
        "message": "Unavailable from EGX source",
        "source": EGXFlowsAdapter.OFFICIAL_URL,
    }

    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, text="<html>changed</html>", request=request)
        )
    ) as client:
        changed = EGXFlowsAdapter(client=client).fetch()
    assert changed["available"] is False
    assert changed["message"] == "Unavailable from EGX source"


def test_egx_flows_adapter_accepts_partial_category_tables():
    html = """
    <table>
      <tr><th>Investor Type</th><th>Buy EGP</th><th>Sell EGP</th></tr>
      <tr><td>Institutions</td><td>100</td><td>70</td></tr>
      <tr><td>Egyptians</td><td>120</td><td>100</td></tr>
    </table>
    """
    parsed = EGXFlowsAdapter.parse_html(html)
    assert parsed == {
        "available": True,
        "investor_types": {
            "institutions": {"buy": 100.0, "sell": 70.0, "net": 30.0}
        },
        "nationality": {
            "egyptians": {"buy": 120.0, "sell": 100.0, "net": 20.0}
        },
    }


def test_portfolio_routes_require_authentication():
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    try:
        assert client.get("/portfolio").status_code == 401
        assert client.post(
            "/portfolio",
            json={"ticker": "TMGH.CA", "quantity": 1, "entry_price": 100},
        ).status_code == 401
        assert client.patch(
            "/portfolio/1/close",
            json={"exit_price": 110},
        ).status_code == 401
        assert client.post(
            "/portfolio/import",
            files={"file": ("holdings.csv", b"ticker,quantity,entry_price\n", "text/csv")},
        ).status_code == 401
        assert client.get("/portfolio/export").status_code == 401
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_user_cannot_close_another_users_position(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    services, _, _ = build_services()
    client = TestClient(create_app(services))

    def register_and_login(email: str) -> dict[str, str]:
        registered = client.post(
            "/auth/register",
            json={
                "email": email,
                "password": "secure-password-1",
                "full_name": "Test Investor",
            },
        )
        assert registered.status_code == 201
        login = client.post(
            "/auth/login",
            json={"email": email, "password": "secure-password-1"},
        )
        assert login.status_code == 200
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    try:
        user_a_headers = register_and_login("user-a@example.com")
        holding = client.post(
            "/portfolio",
            headers=user_a_headers,
            json={"ticker": "TMGH.CA", "quantity": 1, "entry_price": 100},
        )
        assert holding.status_code == 201

        user_b_headers = register_and_login("user-b@example.com")
        response = client.patch(
            f"/portfolio/{holding.json()['id']}/close",
            headers=user_b_headers,
            json={"exit_price": 110},
        )
        assert response.status_code == 404
        user_a_holdings = client.get(
            "/portfolio",
            headers=user_a_headers,
        ).json()["holdings"]
        assert user_a_holdings[0]["trade_id"] == holding.json()["id"]
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_indices_summary_and_chart_data_are_ttl_cached():
    services, provider, flows = build_services()
    client = TestClient(create_app(services))
    try:
        first = client.get("/indices/summary")
        assert first.status_code == 200
        assert [row["index"] for row in first.json()["indices"]] == [
            "EGX30",
            "EGX70",
            "EGX33",
            "EGX100",
        ]
        assert first.json()["indices"][0]["advancers"] > 0
        calls_after_first = provider.calls
        assert flows.calls == 1

        cached = client.get("/indices/summary")
        assert cached.json() == first.json()
        assert provider.calls == calls_after_first
        assert flows.calls == 1

        refreshed = client.get("/indices/summary?refresh=true")
        assert refreshed.status_code == 200
        assert provider.calls > calls_after_first
        assert flows.calls == 2

        scan = client.get("/scan", params={"index": "EGX70"})
        assert scan.status_code == 200
        calls_after_scan = provider.calls
        assert client.get("/scan", params={"index": "EGX70"}).status_code == 200
        assert provider.calls == calls_after_scan
        assert (
            client.get("/scan?index=EGX70&refresh=true").status_code == 200
        )
        assert provider.calls > calls_after_scan

        chart = client.get("/chart-data", params={"ticker": "TMGH.CA"})
        assert chart.status_code == 200
        data = chart.json()
        assert len(data["rsi_14"]) == len(data["candles"])
        assert len(data["egx30_relative"]) == len(data["candles"])
        assert data["rsi_14"][-1]["value"] is not None
        assert data["egx30_relative"][-1]["relative_pct"] is not None
        calls_after_chart = provider.calls
        assert client.get("/chart-data", params={"ticker": "TMGH.CA"}).status_code == 200
        assert provider.calls == calls_after_chart
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_ttl_cache_is_isolated_between_authenticated_users(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    services, provider, _ = build_services()
    client = TestClient(create_app(services))

    def register_and_login(email: str) -> dict[str, str]:
        registered = client.post(
            "/auth/register",
            json={
                "email": email,
                "password": "cache-isolation-password",
                "full_name": "Cache Test",
            },
        )
        assert registered.status_code == 201
        login = client.post(
            "/auth/login",
            json={"email": email, "password": "cache-isolation-password"},
        )
        assert login.status_code == 200
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    try:
        user_a_headers = register_and_login("cache-a@example.com")
        user_b_headers = register_and_login("cache-b@example.com")

        user_a_response = client.get("/indices/summary", headers=user_a_headers)
        assert user_a_response.status_code == 200
        calls_after_user_a = provider.calls
        assert calls_after_user_a > 0

        user_b_response = client.get("/indices/summary", headers=user_b_headers)
        assert user_b_response.status_code == 200
        calls_after_user_b = provider.calls
        assert calls_after_user_b > calls_after_user_a

        assert client.get("/indices/summary", headers=user_a_headers).json() == (
            user_a_response.json()
        )
        assert client.get("/indices/summary", headers=user_b_headers).json() == (
            user_b_response.json()
        )
        assert provider.calls == calls_after_user_b
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_indices_summary_returns_available_breadth_when_one_scan_fails():
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    original_fetch = services.indices_adapter.fetch

    def fail_egx70(index: str) -> tuple[str, ...]:
        if index == "EGX70":
            raise RuntimeError("constituent source unavailable")
        return original_fetch(index)

    services.indices_adapter.fetch = fail_egx70  # type: ignore[method-assign]
    try:
        response = client.get("/indices/summary?refresh=true")
        assert response.status_code == 200
        available = {row["index"] for row in response.json()["indices"]}
        assert available == {"EGX30", "EGX33", "EGX100"}
        assert response.json()["flows"]["available"] is True
    finally:
        services.repository.close()  # type: ignore[attr-defined]


def test_indices_summary_bounds_slow_constituent_provider(monkeypatch):
    services, _, _ = build_services()
    client = TestClient(create_app(services))
    monkeypatch.setattr(api_module, "INDICES_SUMMARY_TIMEOUT_SECONDS", 0.5)
    original_news_fetch = services.news_provider.fetch

    def include_slow_stock(index: str) -> tuple[str, ...]:
        return ("SLOW.CA",) if index == "EGX70" else ()

    def slow_news_fetch(topics, as_of):
        if "SLOW.CA" in topics:
            time.sleep(1)
        return original_news_fetch(topics, as_of)

    services.indices_adapter.fetch = include_slow_stock  # type: ignore[method-assign]
    services.news_provider.fetch = slow_news_fetch  # type: ignore[method-assign]
    try:
        started = time.monotonic()
        response = client.get("/indices/summary?refresh=true")
        elapsed = time.monotonic() - started
        assert response.status_code == 200
        assert elapsed < 1
        assert "EGX30" in {row["index"] for row in response.json()["indices"]}
        assert "EGX70" not in {row["index"] for row in response.json()["indices"]}
    finally:
        services.repository.close()  # type: ignore[attr-defined]
