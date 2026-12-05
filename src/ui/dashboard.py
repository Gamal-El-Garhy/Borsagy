import logging
import os
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta
from io import BytesIO
from typing import Any, cast
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
CAIRO_TZ = ZoneInfo("Africa/Cairo")

I18N = {
    "EN": {
        "title": "Borsagy",
        "language": "Language",
        "language_english": "English",
        "language_arabic": "Arabic",
        "mode": "View mode",
        "investor": "Investor Mode",
        "analyst": "Pro Analyst Mode",
        "investor_advice_view": "My Position",
        "investor_portfolio_view": "My Portfolio",
        "investor_pulse_view": "Market Pulse",
        "analyst_market_view": "Market analysis",
        "analyst_portfolio_view": "Portfolio",
        "watchlist": "Watchlist",
        "scan": "Refresh watchlist",
        "advisor": "I hold a stock, what should I do?",
        "ticker": "Ticker",
        "entry_price": "Entry price (EGP)",
        "get_advice": "Get position advice",
        "gross_pnl": "Gross P&L",
        "net_pnl": "Net P&L",
        "portfolio": "Portfolio",
        "value": "Market value (EGP)",
        "cost": "Cost basis (EGP)",
        "pnl": "Net P&L (EGP)",
        "pnl_pct": "Net P&L (%)",
        "current_price": "Current price (EGP)",
        "status": "Status",
        "open": "Open",
        "buy": "Buy",
        "sell": "Sell",
        "hold": "Hold",
        "company": "Company",
        "daily_change": "Daily change",
        "no_scan": "Select Refresh prices to load the latest market pulse.",
        "refresh_prices": "Refresh prices",
        "index": "Index",
        "starter_index": "Starter 8",
        "egx30": "EGX 30",
        "egx33": "EGX 33",
        "egx70": "EGX 70",
        "egx100": "EGX 100",
        "shariah_only": "Shariah-compliant stocks only (EGX 33)",
        "freshness": "Free Market Data (EOD / ~15-min delay)",
        "latest_candle": "Latest candle",
        "unavailable": "Unavailable",
        "trailing_stop": "Trailing stop",
        "target": "Target",
        "show_details": "Show chart, support, and resistance",
        "save_position": "Save to my portfolio",
        "saved": "Position saved.",
        "support": "Support",
        "resistance": "Resistance",
        "open_positions": "Open positions",
        "close_position": "Sell / Close",
        "close_unavailable": "This position cannot be closed because it has no trade ID.",
        "prepare_export": "Prepare exports",
        "prepare_sample": "Prepare sample Excel",
        "export_ready": "Exports are ready to download.",
        "print_report": "Print report",
        "prepare_trades": "Prepare trades CSV",
        "market_status": "Market status",
        "warning": "Warning",
        "api_error": "The request could not be completed. Check the API connection and try again.",
        "import_error": "Portfolio import failed. Check the file and API connection.",
        "export_error": "Portfolio export failed. Check the API connection and try again.",
        "no_candles": "No candles are available for this ticker.",
        "direction": "Signal",
        "confidence": "Confidence",
        "shariah_status": "Shariah status",
        "settlement_type": "Settlement",
        "warning_banners": "Warnings",
        "veto_reason": "Veto reason",
        "no_holdings": "No open holdings.",
        "no_data": "No market data available for this selection.",
        "timeframe": "Timeframe",
        "quantity": "Quantity",
        "range": "Chart range",
        "date_slice": "Backtest date range",
        "run_backtest": "Run backtest for selected range",
        "backtest": "Backtest metrics",
        "win_rate": "Win Rate",
        "net_return": "Net Return",
        "max_drawdown": "Max Drawdown",
        "sharpe": "Sharpe Ratio",
        "profit_factor": "Profit Factor",
        "trade_history": "Trade history",
        "download_trades": "Download trades CSV",
        "upload": "Import portfolio (.xlsx / .csv)",
        "import": "Import",
        "imported": "Imported",
        "add_position": "Add position",
        "export": "Export portfolio",
        "download_xlsx": "Download .xlsx",
        "download_csv": "Download .csv",
        "sector": "Sector allocation",
        "shariah": "Shariah allocation",
        "concentration": "Portfolio alerts",
        "sample_template": "Download sample Excel",
    },
    "AR": {
        "title": "بورصجي",
        "language": "اللغة",
        "language_english": "الإنجليزية",
        "language_arabic": "العربية",
        "mode": "وضع العرض",
        "investor": "وضع المستثمر",
        "analyst": "وضع المحلل المحترف",
        "investor_advice_view": "مركزي",
        "investor_portfolio_view": "محفظتي",
        "investor_pulse_view": "نبض السوق",
        "analyst_market_view": "تحليل السوق",
        "analyst_portfolio_view": "المحفظة",
        "watchlist": "قائمة المتابعة",
        "scan": "تحديث القائمة",
        "advisor": "أملك سهماً، ماذا أفعل؟",
        "ticker": "السهم",
        "entry_price": "سعر الشراء (جنيه)",
        "get_advice": "احصل على توصية متابعة",
        "gross_pnl": "الربح/الخسارة قبل الرسوم",
        "net_pnl": "صافي الربح/الخسارة",
        "portfolio": "المحفظة",
        "value": "القيمة السوقية (جنيه)",
        "cost": "التكلفة (جنيه)",
        "pnl": "صافي الربح/الخسارة (جنيه)",
        "pnl_pct": "صافي الربح/الخسارة (٪)",
        "current_price": "السعر الحالي (جنيه)",
        "status": "الحالة",
        "open": "مفتوح",
        "buy": "شراء",
        "sell": "بيع",
        "hold": "احتفاظ",
        "company": "الشركة",
        "daily_change": "التغير اليومي",
        "no_scan": "اختر تحديث الأسعار لعرض أحدث بيانات السوق.",
        "refresh_prices": "تحديث الأسعار",
        "index": "المؤشر",
        "starter_index": "أهم ٨ أسهم",
        "egx30": "إي جي إكس ٣٠",
        "egx33": "إي جي إكس ٣٣",
        "egx70": "إي جي إكس ٧٠",
        "egx100": "إي جي إكس ١٠٠",
        "shariah_only": "الأسهم المتوافقة مع الشريعة فقط (إي جي إكس ٣٣)",
        "freshness": "بيانات مجانية (إغلاق يومي / تأخير ~15 دقيقة)",
        "latest_candle": "أحدث شمعة",
        "unavailable": "غير متاح",
        "trailing_stop": "وقف الخسارة المتحرك",
        "target": "المستهدف",
        "show_details": "عرض الرسم والدعم والمقاومة",
        "save_position": "حفظ في محفظتي",
        "saved": "تم حفظ المركز.",
        "support": "الدعم",
        "resistance": "المقاومة",
        "open_positions": "المراكز المفتوحة",
        "close_position": "بيع / إغلاق",
        "close_unavailable": "تعذر إغلاق هذا المركز لعدم توفر رقم الصفقة.",
        "prepare_export": "تجهيز ملفات التصدير",
        "prepare_sample": "تجهيز نموذج إكسل",
        "export_ready": "أصبحت الملفات جاهزة للتنزيل.",
        "print_report": "طباعة التقرير",
        "prepare_trades": "تجهيز سجل الصفقات",
        "market_status": "حالة السوق",
        "warning": "تحذير",
        "api_error": "تعذر إتمام الطلب. تحقق من اتصال واجهة الخدمة ثم أعد المحاولة.",
        "import_error": "تعذر استيراد المحفظة. تحقق من الملف والاتصال بواجهة الخدمة.",
        "export_error": "تعذر تصدير المحفظة. تحقق من الاتصال بواجهة الخدمة ثم أعد المحاولة.",
        "no_candles": "لا تتوفر شموع لهذا السهم.",
        "direction": "الإشارة",
        "confidence": "مستوى الثقة",
        "shariah_status": "الحالة الشرعية",
        "settlement_type": "التسوية",
        "warning_banners": "التحذيرات",
        "veto_reason": "سبب الإيقاف",
        "timeframe": "الإطار الزمني",
        "quantity": "الكمية",
        "range": "نطاق الرسم",
        "date_slice": "الفترة الزمنية للاختبار",
        "run_backtest": "اختبار الفترة المحددة",
        "backtest": "نتائج الاختبار",
        "win_rate": "نسبة الصفقات الرابحة",
        "net_return": "صافي العائد",
        "max_drawdown": "أقصى تراجع",
        "sharpe": "نسبة شارب",
        "profit_factor": "معامل الربح",
        "trade_history": "سجل الصفقات",
        "download_trades": "تنزيل سجل الصفقات CSV",
        "upload": "استيراد المحفظة (.xlsx / .csv)",
        "import": "استيراد",
        "imported": "تم الاستيراد",
        "add_position": "إضافة مركز",
        "export": "تصدير المحفظة",
        "download_xlsx": "تنزيل .xlsx",
        "download_csv": "تنزيل .csv",
        "sector": "توزيع القطاعات",
        "shariah": "التوزيع الشرعي",
        "no_holdings": "لا توجد مراكز مفتوحة.",
        "no_data": "لا توجد بيانات سوق لهذا الاختيار.",
        "concentration": "تنبيهات المحفظة",
        "sample_template": "تنزيل نموذج إكسل",
    },
}

RANGE_DAYS = {"1M": 30, "3M": 90, "6M": 180, "1Y": 365, "3Y": 1095}
SECTOR_NAMES_AR = {
    "Real Estate": "العقارات",
    "Telecommunications": "الاتصالات",
    "Industrial": "الصناعة",
    "Banking": "البنوك",
    "Financial Services": "الخدمات المالية",
    "Chemicals": "الكيماويات",
    "Construction": "الإنشاءات",
    "Healthcare and Pharmaceuticals": "الرعاية الصحية والأدوية",
    "Technology": "التكنولوجيا",
    "EGX": "البورصة المصرية",
    "Unknown": "غير معروف",
}

TELDA_CSS = """
<style>
.stApp { background: #f7f9f8; }
.block-container { max-width: 1180px; padding-top: 1.5rem; }
[data-testid="stSidebar"] { direction: rtl; }
.stContainer, [data-testid="stVerticalBlock"] { border-radius: 16px; }
.stButton > button, .stDownloadButton > button {
  border-radius: 999px; border: 1px solid #dfe7e3; min-height: 44px;
  font-weight: 700; padding: 0.55rem 1rem;
}
.stButton > button[kind="primary"], .stDownloadButton > button {
  background: #087f5b; color: white; border-color: #087f5b;
}
.stAlert { border-radius: 16px; border: 1px solid #e2e8e5; }
.stMetric { background: white; border: 1px solid #e7ece9; border-radius: 16px; padding: 16px; }
.advice-card { background: white; border: 1px solid #e7ece9; border-radius: 16px;
  padding: 22px; box-shadow: 0 8px 24px rgba(20,48,38,.06); }
.pulse-card { background: white; border: 1px solid #e7ece9; border-radius: 16px;
  padding: 16px; min-height: 150px; }
.gain { color: #087f5b; font-weight: 800; } .loss { color: #d95d50; font-weight: 800; }
.pill { display:inline-block; border-radius:999px; padding:5px 10px; font-size:.82rem;
  background:#edf7f2; color:#087f5b; } .pill.warn { background:#fff0ed; color:#c94a3a; }
@media (max-width: 768px) {
  .block-container { padding: 0.75rem 0.75rem 2rem; }
  [data-testid="stColumn"] { width: 100% !important; flex: 1 1 100% !important; }
  .stButton > button, .stDownloadButton > button,
  .stTextInput input, .stNumberInput input, .stSelectbox div,
  .stFileUploader, [data-baseweb="select"] { width: 100% !important; }
  .js-plotly-plot, .plot-container { max-width: 100% !important; overflow:hidden; }
}
@media print {
  [data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stToolbar"],
  [data-testid="stStatusWidget"], [data-testid="stDecoration"], .stButton,
  .stDownloadButton, .stFileUploader, [data-testid="stDateInput"],
  [data-testid="stSelectbox"], [data-testid="stNumberInput"],
  [data-testid="stSegmentedControl"], [data-testid="stToggle"] { display: none !important; }
  .stApp, .main, .block-container { background: white !important; color: black !important;
    max-width: none !important; padding: 0 !important; }
  .advice-card, .pulse-card, .stMetric { box-shadow: none !important;
    break-inside: avoid; border-color: #888 !important; }
  .js-plotly-plot { break-inside: avoid; }
}
.rtl-app, .rtl-app * { direction: rtl; text-align: right; }
.ltr-app, .ltr-app * { direction: ltr; text-align: left; }
</style>
"""

@st.cache_data(ttl=300)
def _load_market_freshness() -> datetime | None:
    result = _api_get("/market-freshness")
    if not isinstance(result, dict):
        return None
    timestamp = result.get("latest_candle_timestamp")
    if not isinstance(timestamp, str) or not timestamp:
        return None
    try:
        parsed = datetime.fromisoformat(timestamp)
    except ValueError:
        logging.warning("Market freshness returned an invalid timestamp: %r", timestamp)
        return None
    return parsed


def _api_get(
    path: str,
    params: Mapping[str, str | int | float | bool | None] | None = None,
    language: str | None = None,
) -> Any:
    try:
        response = httpx.get(
            f"{API_BASE_URL}{path}",
            params=params,
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        logging.exception("API GET failed for %s", path)
        st.error(
            _translate(language or st.session_state.get("language_code", "EN"), "api_error")
        )
        return None


@st.cache_data(ttl=300, max_entries=16)
def _load_stocks(index: str = "STARTER8", shariah_only: bool = False) -> Any:
    return _api_get(
        "/stocks",
        {"index": index, "shariah_only": str(shariah_only).lower()},
    )


@st.cache_data(ttl=300, max_entries=100)
def _load_single_stock(ticker: str) -> Any:
    today = datetime.now(CAIRO_TZ).date()
    return _api_get(
        "/candles",
        {
            "ticker": ticker,
            "timeframe": "1d",
            **_date_range_params(today - timedelta(days=365), today),
        },
    )


@st.cache_data(ttl=300, max_entries=1000)
def _load_chart_data(ticker: str, timeframe: str, start: date, end: date) -> Any:
    return _api_get(
        "/chart-data",
        {
            "ticker": ticker,
            "timeframe": timeframe,
            **_date_range_params(start, end),
        },
    )


def _api_post(
    path: str,
    payload: Mapping[str, Any],
    language: str | None = None,
) -> Any:
    try:
        response = httpx.post(
            f"{API_BASE_URL}{path}",
            json=payload,
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        logging.exception("API POST failed for %s", path)
        st.error(
            _translate(language or st.session_state.get("language_code", "EN"), "api_error")
        )
        return None


def _api_patch(
    path: str,
    payload: Mapping[str, Any] | None = None,
    language: str | None = None,
) -> Any:
    try:
        response = httpx.patch(
            f"{API_BASE_URL}{path}",
            json=payload or {},
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        logging.exception("API PATCH failed for %s", path)
        st.error(
            _translate(language or st.session_state.get("language_code", "EN"), "api_error")
        )
        return None


def _translate(language: str, key: str) -> str:
    return I18N[language][key]


def _localized_warning(warning: str, language: str) -> str:
    if language != "AR":
        return warning
    if warning.startswith("RED: GEOPOLITICAL HIGH RISK"):
        ticker = warning.partition(" for ")[2]
        suffix = f" على {ticker}" if ticker else ""
        return f"تحذير أحمر: مخاطر جيوسياسية مرتفعة{suffix}"
    if warning.startswith("Stock concentration above"):
        return f"تركيز مرتفع في السهم: {warning.rsplit(': ', 1)[-1]}"
    if warning.startswith("Sector concentration above"):
        sector = warning.rsplit(": ", 1)[-1]
        return f"تركيز مرتفع في القطاع: {SECTOR_NAMES_AR.get(sector, 'قطاع آخر')}"
    return "تحذير من بيانات السوق"


def _date_range_params(start_date: date, end_date: date) -> dict[str, str]:
    start = datetime.combine(start_date, time.min, tzinfo=CAIRO_TZ)
    end = datetime.combine(end_date, time.max, tzinfo=CAIRO_TZ)
    return {"start": start.isoformat(), "end": end.isoformat()}


def _company_name(stock: Mapping[str, Any], language: str) -> str:
    key = "name_ar" if language == "AR" else "name_en"
    return str(stock.get(key) or stock.get("ticker", ""))


def _direction_label(direction: str, language: str) -> str:
    key = {"BUY": "buy", "SELL": "sell", "HOLD": "hold"}.get(direction, "hold")
    return _translate(language, key)


def _index_label(index: str, language: str) -> str:
    key = {
        "STARTER8": "starter_index",
        "EGX30": "egx30",
        "EGX33": "egx33",
        "EGX70": "egx70",
        "EGX100": "egx100",
    }.get(index, "starter_index")
    return _translate(language, key)


def _range_label(period: str, language: str) -> str:
    if language != "AR":
        return period
    return {
        "1M": "شهر",
        "3M": "٣ أشهر",
        "6M": "٦ أشهر",
        "1Y": "سنة",
        "3Y": "٣ سنوات",
    }[period]


def _timeframe_label(timeframe: str, language: str) -> str:
    if language != "AR":
        return "Daily" if timeframe == "1d" else "Hourly"
    return "يومي" if timeframe == "1d" else "ساعي"


def _exit_reason_label(reason: str, language: str) -> str:
    if language != "AR":
        return reason.replace("_", " ").title()
    return {
        "END_OF_DATA": "نهاية البيانات",
        "STOP_LOSS": "وقف الخسارة",
        "TARGET": "تحقيق المستهدف",
    }.get(reason, "غير محدد")


def _render_watchlist(language: str) -> None:
    st.subheader(_translate(language, "watchlist"))
    if st.button(_translate(language, "scan"), key="scan_watchlist"):
        results = _api_get("/scan", language=language)
        if results is not None:
            st.session_state["scan_results"] = results
    results = st.session_state.get("scan_results")
    if results is None:
        results = _api_get("/scan", language=language)
        if results is not None:
            st.session_state["scan_results"] = results
    if results is None:
        return
    rows = []
    for result in results:
        rows.append({
            _translate(language, "ticker"): result["ticker"],
            _translate(language, "direction"): _direction_label(result["direction"], language),
            _translate(language, "confidence"): f"{result['confidence']:.0%}",
            _translate(language, "shariah_status"): (
                "متوافق" if language == "AR" and result["shariah_status"] == "EGX33_VERIFIED"
                else "غير متحقق" if language == "AR"
                else "Verified" if result["shariah_status"] == "EGX33_VERIFIED"
                else "Unverified"
            ),
            _translate(language, "settlement_type"): (
                "تسوية فورية" if language == "AR" and result["settlement_type"] == "T0"
                else "تسوية بعد يومين" if language == "AR"
                else "Same day" if result["settlement_type"] == "T0"
                else "Two business days"
            ),
            _translate(language, "warning_banners"): "، ".join(
                _localized_warning(banner, language)
                for banner in result.get("warning_banners", [])
            ) or "—",
            _translate(language, "veto_reason"): (
                _translate(language, "no_candles")
                if result.get("veto_reason") == "No candles available"
                else "—"
            ),
        })
    frame = pd.DataFrame(rows)
    if not frame.empty:
        for result in results:
            for banner in result.get("warning_banners", []):
                if banner.startswith("RED:"):
                    st.error(
                        _localized_warning(
                            _localized_warning(banner, language),
                            language,
                        )
                    )
        st.dataframe(
            frame,
            width="stretch",
            hide_index=True,
            alt=(
                "جدول إشارات الأسهم وحالتها وتحذيراتها"
                if language == "AR"
                else "Stock signals, statuses, and warnings"
            ),
        )


def _render_portfolio_summary(language: str) -> dict[str, Any] | None:
    summary = _api_get("/portfolio", language=language)
    if not isinstance(summary, dict) or not summary:
        return None
    st.subheader(_translate(language, "portfolio"))
    columns = st.columns(3)
    columns[0].metric(_translate(language, "value"), f"{summary['total_market_value']:,.2f}")
    columns[1].metric(_translate(language, "cost"), f"{summary['cost_basis']:,.2f}")
    columns[2].metric(_translate(language, "pnl"), f"{summary['net_pnl_egp']:,.2f}")
    for warning in summary.get("concentration_warnings", []):
        st.error(_localized_warning(warning, language))
    return summary


def _render_investor_advice(
    language: str,
    stocks: Sequence[Mapping[str, Any]],
) -> None:
    with st.container(border=True):
        ticker = st.selectbox(
            _translate(language, "ticker"),
            [stock["ticker"] for stock in stocks],
            format_func=lambda value: next(
                (
                    f"{_company_name(stock, language)} ({value})"
                    for stock in stocks
                    if stock["ticker"] == value
                ),
                str(value),
            ),
            key="investor_ticker",
        )
        entry_price = st.number_input(
            _translate(language, "entry_price"),
            min_value=0.01,
            value=10.0,
            key="investor_entry",
        )
        if st.button(
            _translate(language, "get_advice"),
            key="get_investor_advice",
            type="primary",
            width="stretch",
        ):
            advice = _api_post(
                "/advise",
                {"ticker": ticker, "entry_price": entry_price},
                language=language,
            )
            if advice:
                st.session_state["investor_advice"] = advice

    advice = st.session_state.get("investor_advice")
    if not advice:
        return
    action_labels = {
        "HOLD_TRAILING_STOP": ("احتفاظ مع وقف متحرك", "Hold with trailing stop"),
        "TAKE_PROFIT_ZONE": ("منطقة جني الأرباح", "Take-profit zone"),
        "CAUTION_SUPPORT_BREAK": ("حذر: كسر الدعم", "Caution: support break"),
    }
    action = action_labels.get(
        advice["action_code"],
        ("توصية متابعة", "Position guidance"),
    )[0 if language == "AR" else 1]
    pnl = float(advice["net_pnl_pct"])
    with st.container(border=True, key="advice_card"):
        st.metric(_translate(language, "net_pnl"), f"{pnl:+.2f}%")
        st.subheader(action)
        stop = advice["suggested_trailing_stop"]
        target = advice["next_resistance_target"]
        st.write(
            f"{_translate(language, 'trailing_stop')}: "
            f"{f'{stop:,.2f} EGP' if stop is not None else '—'}"
        )
        st.write(
            f"{_translate(language, 'target')}: "
            f"{f'{target:,.2f} EGP' if target is not None else '—'}"
        )
    for banner in advice.get("warning_banners", []):
        st.error(_localized_warning(banner, language))
    if st.toggle(_translate(language, "show_details"), key="show_advice_details"):
        st.write(
            f"{_translate(language, 'support')}: "
            f"{advice['nearest_support'] or '—'} EGP  |  "
            f"{_translate(language, 'resistance')}: "
            f"{advice['nearest_resistance'] or '—'} EGP"
        )
        candles = _load_single_stock(advice["ticker"])
        if candles:
            chart_candles = sorted(candles, key=lambda item: item["timestamp"])
            close_label = "سعر الإغلاق" if language == "AR" else "Closing price"
            close_series = (
                pd.DataFrame(chart_candles)
                .set_index("timestamp")["close"]
                .rename(close_label)
            )
            st.line_chart(
                close_series,
                width="stretch",
                alt=(
                    "تغير أسعار الإغلاق للسهم"
                    if language == "AR"
                    else "Stock closing prices over time"
                ),
            )
        else:
            st.info(_translate(language, "no_candles"))
    if st.button(
        _translate(language, "save_position"),
        key="save_investor_position",
        width="stretch",
    ):
        created = _api_post(
            "/portfolio",
            {"ticker": advice["ticker"], "quantity": 1, "entry_price": entry_price},
            language=language,
        )
        if created:
            st.success(_translate(language, "saved"))


def _render_portfolio_rows(
    language: str,
    summary: Mapping[str, Any],
) -> None:
    holdings = summary.get("holdings", [])
    if not holdings:
        st.info(_translate(language, "no_holdings"))
        return
    st.subheader(_translate(language, "open_positions"))
    for holding in holdings:
        with st.container(border=True):
            name_key = "name_ar" if language == "AR" else "name_en"
            st.markdown(
                f"**{holding.get(name_key) or holding['ticker']}** · {holding['ticker']}"
            )
            st.badge(
                _translate(language, "open"),
                color="green",
                icon=":material/check_circle:",
            )
            value_col, pnl_col, percent_col = st.columns(3)
            value_col.metric(
                _translate(language, "value"),
                f"{holding['market_value']:,.2f} EGP",
            )
            pnl_col.metric(
                _translate(language, "pnl"),
                f"{holding['net_pnl_egp']:+,.2f} EGP",
            )
            percent_col.metric(
                _translate(language, "pnl_pct"),
                f"{holding['net_pnl_pct']:+.2f}%",
            )
            trade_id = holding.get("trade_id")
            if trade_id is None:
                st.error(_translate(language, "close_unavailable"))
            elif st.button(
                _translate(language, "close_position"),
                key=f"close_investor_{trade_id}",
                type="secondary",
            ):
                closed = _api_patch(
                    f"/portfolio/{trade_id}/close",
                    language=language,
                )
                if closed:
                    st.session_state.pop("investor_exports", None)
                    st.session_state.pop("analyst_exports", None)
                    st.rerun()


def _render_export_actions(language: str, key_prefix: str) -> None:
    export_state_key = f"{key_prefix}_exports"
    if st.button(
        _translate(language, "prepare_export"),
        key=f"{key_prefix}_prepare_exports",
    ):
        prepared: dict[str, tuple[bytes, str]] = {}
        for file_format in ("xlsx", "csv"):
            try:
                response = httpx.get(
                    f"{API_BASE_URL}/portfolio/export",
                    params={"format": file_format},
                    timeout=30.0,
                )
                response.raise_for_status()
                prepared[file_format] = (
                    response.content,
                    response.headers.get("content-type", "application/octet-stream"),
                )
            except httpx.HTTPError:
                logging.exception("Portfolio export failed for %s", file_format)
                st.error(_translate(language, "export_error"))
                return
        st.session_state[export_state_key] = prepared
        st.success(_translate(language, "export_ready"))

    cached_exports = st.session_state.get(export_state_key)
    if cached_exports:
        xlsx_col, csv_col, print_col = st.columns(3)
        xlsx_data, xlsx_type = cached_exports["xlsx"]
        csv_data, csv_type = cached_exports["csv"]
        xlsx_col.download_button(
            _translate(language, "download_xlsx"),
            xlsx_data,
            "محفظتي.xlsx" if language == "AR" else "borsagy_portfolio.xlsx",
            xlsx_type,
            key=f"{key_prefix}_download_xlsx",
            width="stretch",
        )
        csv_col.download_button(
            _translate(language, "download_csv"),
            csv_data,
            "محفظتي.csv" if language == "AR" else "borsagy_portfolio.csv",
            csv_type,
            key=f"{key_prefix}_download_csv",
            width="stretch",
        )
        if print_col.button(
            _translate(language, "print_report"),
            key=f"{key_prefix}_print",
            width="stretch",
        ):
            st.html(
                "<script>window.parent.print();</script>",
                width="content",
                unsafe_allow_javascript=True,
            )


def _render_investor_portfolio(
    language: str,
    stocks: Sequence[Mapping[str, Any]],
) -> None:
    summary = _render_portfolio_summary(language)
    if summary:
        _render_portfolio_rows(language, summary)
    with st.form("investor_position_form"):
        ticker = st.selectbox(
            _translate(language, "ticker"),
            [stock["ticker"] for stock in stocks],
            format_func=lambda value: next(
                (
                    f"{_company_name(stock, language)} ({value})"
                    for stock in stocks
                    if stock["ticker"] == value
                ),
                str(value),
            ),
            key="investor_portfolio_ticker",
        )
        quantity = st.number_input(_translate(language, "quantity"), min_value=0.01, value=1.0)
        price = st.number_input(
            _translate(language, "entry_price"),
            min_value=0.01,
            value=10.0,
        )
        submitted = st.form_submit_button(
            _translate(language, "add_position"),
            width="stretch",
        )
    if submitted and _api_post(
        "/portfolio",
        {"ticker": ticker, "quantity": quantity, "entry_price": price},
        language=language,
    ):
        st.session_state.pop("investor_exports", None)
        st.session_state.pop("analyst_exports", None)
        st.rerun()

    upload, sample_action = st.columns(2)
    upload_file = upload.file_uploader(
        _translate(language, "upload"),
        type=["xlsx", "csv"],
        key="investor_portfolio_upload",
    )
    if upload_file is not None and st.button(
        _translate(language, "import"),
        key="investor_import",
    ):
        _import_portfolio(upload_file.name, upload_file.getvalue(), language)
    if sample_action.button(
        _translate(language, "prepare_sample"),
        key="investor_prepare_sample",
    ):
        sample_buffer = BytesIO()
        sample = (
            {"السهم": "TMGH", "الكمية": 1, "سعر الشراء": 50}
            if language == "AR"
            else {"ticker": "TMGH", "quantity": 1, "entry_price": 50}
        )
        pd.DataFrame([sample]).to_excel(sample_buffer, index=False, engine="openpyxl")
        st.session_state["investor_sample_xlsx"] = sample_buffer.getvalue()
    if sample_data := st.session_state.get("investor_sample_xlsx"):
        sample_action.download_button(
            _translate(language, "sample_template"),
            sample_data,
            "نموذج_بورصجي.xlsx" if language == "AR" else "borsagy_sample.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="investor_sample_download",
            width="stretch",
        )
    _render_export_actions(language, "investor")


def _import_portfolio(file_name: str, content: bytes, language: str) -> None:
    try:
        response = httpx.post(
            f"{API_BASE_URL}/portfolio/import",
            files={"file": (file_name, content)},
            timeout=30.0,
        )
        response.raise_for_status()
        st.success(f"{_translate(language, 'imported')}: {len(response.json())}")
        st.session_state.pop("investor_exports", None)
        st.session_state.pop("analyst_exports", None)
        st.rerun()
    except httpx.HTTPError:
        logging.exception("Portfolio import failed")
        st.error(_translate(language, "import_error"))


def _render_market_pulse(language: str) -> None:
    index_options = ["STARTER8", "EGX30", "EGX33", "EGX70", "EGX100"]
    index_label = st.segmented_control(
        _translate(language, "index"),
        index_options,
        default=index_options[0],
        format_func=lambda value: _index_label(value, language),
        key="investor_index",
        wrap=True,
    )
    shariah_only = st.toggle(
        _translate(language, "shariah_only"),
        value=False,
        key="investor_shariah",
    )
    if st.button(
        _translate(language, "refresh_prices"),
        key="refresh_market_pulse",
        width="stretch",
    ):
        results = _api_get(
            "/scan",
            {
                "index": cast(str, index_label),
                "shariah_only": str(shariah_only).lower(),
            },
            language=language,
        )
        if results is not None:
            st.session_state["market_pulse"] = results
    results = st.session_state.get("market_pulse")
    if not results:
        st.info(_translate(language, "no_scan"))
        return
    cols = st.columns(3)
    for position, result in enumerate(results):
        with cols[position % 3].container(border=True):
            name_key = "name_ar" if language == "AR" else "name_en"
            st.markdown(f"**{result.get(name_key) or result['ticker']}**")
            st.caption(result["ticker"])
            last_close = result.get("last_close")
            st.metric(
                _translate(language, "current_price"),
                f"{last_close:,.2f} EGP" if last_close is not None else "—",
                (
                    f"{result['daily_change_pct']:+.2f}%"
                    if result.get("daily_change_pct") is not None
                    else None
                ),
                delta_description=_translate(language, "daily_change"),
            )
            st.badge(
                _direction_label(result["direction"], language),
                color="green" if result["direction"] == "BUY" else "red"
                if result["direction"] == "SELL" else "gray",
                icon=":material/trending_up:" if result["direction"] == "BUY"
                else ":material/trending_down:" if result["direction"] == "SELL"
                else ":material/pause_circle:",
            )


def _render_investor_mode(language: str) -> None:
    selected_view = st.segmented_control(
        _translate(language, "mode"),
        ["ADVICE", "PORTFOLIO", "PULSE"],
        default="ADVICE",
        format_func=lambda value: _translate(
            language,
            {
                "ADVICE": "investor_advice_view",
                "PORTFOLIO": "investor_portfolio_view",
                "PULSE": "investor_pulse_view",
            }[value],
        ),
        key="investor_view",
        wrap=True,
    )
    if selected_view == "PULSE":
        _render_market_pulse(language)
        return
    stocks = _load_stocks("STARTER8", False) or []
    if not stocks:
        return
    if selected_view == "PORTFOLIO":
        _render_investor_portfolio(language, stocks)
    else:
        _render_investor_advice(language, stocks)


def _chart_figure(
    candles: Sequence[Mapping[str, Any]],
    levels: Sequence[Mapping[str, Any]],
    language: str,
) -> go.Figure:
    current_price = float(candles[-1]["close"]) if candles else 0.0
    unique_support = sorted({
        float(level["price"]) for level in levels
        if level["kind"] == "support" and float(level["price"]) < current_price
    }, reverse=True)[:2]
    unique_resistance = sorted({
        float(level["price"]) for level in levels
        if level["kind"] == "resistance" and float(level["price"]) > current_price
    })[:2]
    nearest_levels = [
        {"price": price, "kind": "support"} for price in unique_support
    ] + [
        {"price": price, "kind": "resistance"} for price in unique_resistance
    ]
    figure = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.72, 0.28],
    )
    dates = [candle["timestamp"] for candle in candles]
    figure.add_trace(
        go.Candlestick(
            x=dates,
            open=[candle["open"] for candle in candles],
            high=[candle["high"] for candle in candles],
            low=[candle["low"] for candle in candles],
            close=[candle["close"] for candle in candles],
            name=("الافتتاح/الأعلى/الأدنى/الإغلاق" if language == "AR" else "OHLC"),
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Bar(
            x=dates,
            y=[candle["volume"] for candle in candles],
            name=("حجم التداول" if language == "AR" else "Volume"),
            marker_color="#78909c",
        ),
        row=2,
        col=1,
    )
    for level in nearest_levels:
        color = "#c62828" if level["kind"] == "resistance" else "#2e7d32"
        label = (
            "المقاومة"
            if language == "AR" and level["kind"] == "resistance"
            else "الدعم"
            if language == "AR"
            else str(level["kind"]).title()
        )
        figure.add_hline(
            y=level["price"],
            line_dash="dot",
            line_color=color,
            annotation_text=f"{label} {level['price']:.2f}",
            row=1,
            col=1,
        )
    figure.update_layout(
        height=650,
        margin=dict(l=10, r=10, t=35, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis_rangeslider_visible=True,
        xaxis_rangeslider_thickness=0.08,
        title=_translate(language, "range"),
    )
    figure.update_xaxes(
        rangeselector={
            "buttons": [
                {
                    "count": 1,
                    "label": "شهر" if language == "AR" else "1M",
                    "step": "month",
                    "stepmode": "backward",
                },
                {
                    "count": 3,
                    "label": "٣ أشهر" if language == "AR" else "3M",
                    "step": "month",
                    "stepmode": "backward",
                },
                {
                    "count": 6,
                    "label": "٦ أشهر" if language == "AR" else "6M",
                    "step": "month",
                    "stepmode": "backward",
                },
                {
                    "count": 1,
                    "label": "سنة" if language == "AR" else "1Y",
                    "step": "year",
                    "stepmode": "backward",
                },
                {
                    "count": 3,
                    "label": "٣ سنوات" if language == "AR" else "3Y",
                    "step": "year",
                    "stepmode": "backward",
                },
            ]
        },
        row=1,
        col=1,
    )
    return figure


def _render_backtest(
    language: str,
    ticker: str,
    timeframe: str,
    start: date,
    end: date,
) -> None:
    if st.button(
        _translate(language, "run_backtest"),
        key="run_backtest",
    ):
        result = _api_post(
            "/backtest",
            {
                "ticker": ticker,
                "timeframe": timeframe,
                **_date_range_params(start, end),
            },
            language=language,
        )
        if result:
            st.session_state["backtest_result"] = result
            st.session_state.pop("prepared_backtest_csv", None)
    result = st.session_state.get("backtest_result")
    if not result:
        return
    st.subheader(_translate(language, "backtest"))
    metrics = st.columns(5)
    metrics[0].metric(_translate(language, "win_rate"), f"{result['win_rate']:.2f}%")
    metrics[1].metric(_translate(language, "net_return"), f"{result['total_net_return_pct']:.2f}%")
    metrics[2].metric(_translate(language, "max_drawdown"), f"{result['max_drawdown_pct']:.2f}%")
    metrics[3].metric(_translate(language, "sharpe"), f"{result['sharpe_ratio']:.2f}")
    profit_factor = result["profit_factor"]
    profit_factor_text = (
        "∞" if profit_factor == "Infinity" else f"{float(profit_factor):.2f}"
    )
    metrics[4].metric(_translate(language, "profit_factor"), profit_factor_text)
    st.subheader(_translate(language, "trade_history"))
    trades = result["trades"]
    trade_columns = {
        "ticker": _translate(language, "ticker"),
        "entry_timestamp": "وقت الدخول" if language == "AR" else "Entry time",
        "exit_timestamp": "وقت الخروج" if language == "AR" else "Exit time",
        "entry_price": _translate(language, "entry_price"),
        "exit_price": "سعر البيع" if language == "AR" else "Exit price",
        "quantity": _translate(language, "quantity"),
        "net_pnl_egp": _translate(language, "pnl"),
        "net_return_pct": _translate(language, "net_return"),
        "exit_reason": "سبب الخروج" if language == "AR" else "Exit reason",
    }
    trade_frame = pd.DataFrame(trades)
    if "exit_reason" in trade_frame:
        trade_frame["exit_reason"] = trade_frame["exit_reason"].map(
            lambda value: _exit_reason_label(value, language)
        )
    trade_frame = trade_frame.rename(columns=trade_columns)
    st.dataframe(
        trade_frame,
        width="stretch",
        hide_index=True,
        alt=(
            "سجل صفقات الاختبار التاريخي"
            if language == "AR"
            else "Historical backtest trades"
        ),
    )
    csv_key = "prepared_backtest_csv"
    if st.button(_translate(language, "prepare_trades"), key="prepare_backtest_csv"):
        st.session_state[csv_key] = (
            trade_frame.to_csv(index=False).encode("utf-8-sig")
        )
    if csv_data := st.session_state.get(csv_key):
        st.download_button(
            _translate(language, "download_trades"),
            csv_data,
            "سجل_الاختبار.csv" if language == "AR" else "borsagy_backtest_trades.csv",
            "text/csv",
            key="download_backtest_csv",
        )


def _render_portfolio_manager(
    language: str,
    stocks: Sequence[Mapping[str, Any]],
) -> None:
    upload = st.file_uploader(
        _translate(language, "upload"),
        type=["xlsx", "csv"],
        key="portfolio_upload",
    )
    if upload is not None and st.button(_translate(language, "import"), key="import_portfolio"):
        _import_portfolio(upload.name, upload.getvalue(), language)

    with st.form("add_position"):
        ticker = st.selectbox(
            _translate(language, "ticker"),
            [stock["ticker"] for stock in stocks],
            format_func=lambda value: next(
                (
                    f"{_company_name(stock, language)} ({value})"
                    for stock in stocks
                    if stock["ticker"] == value
                ),
                str(value),
            ),
            key="portfolio_ticker",
        )
        quantity = st.number_input(_translate(language, "quantity"), min_value=0.01, value=1.0)
        entry_price = st.number_input(
            _translate(language, "entry_price"),
            min_value=0.01,
            value=10.0,
            key="portfolio_entry",
        )
        add_submitted = st.form_submit_button(_translate(language, "add_position"))
    if add_submitted and _api_post(
        "/portfolio",
        {"ticker": ticker, "quantity": quantity, "entry_price": entry_price},
        language=language,
    ):
        st.session_state.pop("investor_exports", None)
        st.session_state.pop("analyst_exports", None)
        st.rerun()

    summary = _render_portfolio_summary(language)
    if not summary:
        return
    _render_portfolio_rows(language, summary)
    _render_export_actions(language, "analyst")
    sector_col, shariah_col = st.columns(2)
    if summary["sector_allocation"]:
        sector_fig = go.Figure(
            go.Pie(
                labels=[
                    (
                        SECTOR_NAMES_AR.get(sector, "قطاعات أخرى")
                        if language == "AR"
                        else sector
                    )
                    for sector in summary["sector_allocation"]
                ],
                values=list(summary["sector_allocation"].values()),
                hole=0.45,
            )
        )
        sector_fig.update_layout(title=_translate(language, "sector"))
        sector_col.plotly_chart(
            sector_fig,
            width="stretch",
            alt=(
                "توزيع قيمة المحفظة على القطاعات"
                if language == "AR"
                else "Portfolio value by sector"
            ),
        )
    if summary["shariah_breakdown"]:
        shariah_fig = go.Figure(
            go.Pie(
                labels=[
                    (
                        "متوافق مع مؤشر الشريعة"
                        if language == "AR" and status == "EGX33_VERIFIED"
                        else "غير متحقق شرعياً"
                        if language == "AR"
                        else "EGX 33 verified"
                        if status == "EGX33_VERIFIED"
                        else "Not verified"
                    )
                    for status in summary["shariah_breakdown"]
                ],
                values=list(summary["shariah_breakdown"].values()),
                hole=0.45,
            )
        )
        shariah_fig.update_layout(title=_translate(language, "shariah"))
        shariah_col.plotly_chart(
            shariah_fig,
            width="stretch",
            alt=(
                "توزيع المحفظة حسب التوافق الشرعي"
                if language == "AR"
                else "Portfolio value by Shariah verification"
            ),
        )


def _render_analyst_mode(
    language: str,
) -> None:
    selected_view = st.segmented_control(
        _translate(language, "mode"),
        ["MARKET", "PORTFOLIO"],
        default="MARKET",
        format_func=lambda value: _translate(
            language,
            "analyst_market_view" if value == "MARKET" else "analyst_portfolio_view",
        ),
        key="analyst_view",
    )
    if selected_view == "PORTFOLIO":
        stocks = _load_stocks("STARTER8", False) or []
        if stocks:
            _render_portfolio_manager(language, stocks)
        return

    index_options = ["STARTER8", "EGX30", "EGX33", "EGX70", "EGX100"]
    index_label = st.segmented_control(
        _translate(language, "index"),
        index_options,
        default=index_options[0],
        format_func=lambda value: _index_label(value, language),
        key="analyst_index",
        wrap=True,
    )
    shariah_only = st.toggle(
        _translate(language, "shariah_only"),
        key="analyst_shariah",
    )
    stocks = _load_stocks(cast(str, index_label), shariah_only) or []
    if not stocks:
        st.info(_translate(language, "no_data"))
        return
    stock_col, timeframe_col, range_col = st.columns(3)
    ticker = stock_col.selectbox(
        _translate(language, "ticker"),
        [stock["ticker"] for stock in stocks],
        format_func=lambda value: next(
            (
                f"{_company_name(stock, language)} ({value})"
                for stock in stocks
                if stock["ticker"] == value
            ),
            str(value),
        ),
        key="analyst_ticker",
    )
    timeframe = timeframe_col.selectbox(
        _translate(language, "timeframe"),
        ["1d", "1h"],
        format_func=lambda value: _timeframe_label(value, language),
    )
    range_label = range_col.selectbox(
        _translate(language, "range"),
        list(RANGE_DAYS),
        format_func=lambda value: _range_label(value, language),
        index=3,
    )
    today = datetime.now(CAIRO_TZ).date()
    default_start = today - timedelta(days=RANGE_DAYS[range_label])
    selected_dates = st.date_input(
        _translate(language, "date_slice"),
        value=(default_start, today),
        max_value=today,
        key="backtest_dates",
    )
    if isinstance(selected_dates, tuple):
        date_pair = cast(tuple[date | None, date | None], selected_dates)
        start = date_pair[0] or default_start
        end = date_pair[1] or today
    elif selected_dates is None:
        start, end = default_start, today
    else:
        start = end = selected_dates
    chart_data = _load_chart_data(ticker, timeframe, default_start, today)
    if chart_data is None:
        return
    chart_candles = chart_data["candles"]
    if not chart_candles:
        st.info(_translate(language, "no_data"))
    else:
        st.plotly_chart(
            _chart_figure(chart_candles, chart_data["levels"], language),
            width="stretch",
            alt=(
                "الرسم السعري وحجم التداول ومستويات الدعم والمقاومة"
                if language == "AR"
                else "Price, trading volume, support, and resistance"
            ),
        )
    _render_backtest(language, ticker, timeframe, start, end)


def main() -> None:
    st.set_page_config(page_title="Borsagy", layout="wide")
    st.markdown(TELDA_CSS, unsafe_allow_html=True)
    language_col, mode_col, _ = st.columns([1, 1, 4])
    current_language = st.session_state.get("language_code", "EN")
    language = language_col.segmented_control(
        _translate(current_language, "language"),
        ["EN", "AR"],
        default=current_language,
        format_func=lambda value: _translate(
            current_language,
            "language_english" if value == "EN" else "language_arabic",
        ),
        key="language_code",
    )
    language = cast(str, language)
    language_direction = "rtl" if language == "AR" else "ltr"
    st.markdown(
        f"<style>.stApp, .stApp * {{ direction: {language_direction}; "
        f"text-align: {'right' if language == 'AR' else 'left'}; }}</style>",
        unsafe_allow_html=True,
    )
    mode_label = mode_col.selectbox(
        _translate(language, "mode"),
        ["INVESTOR", "ANALYST"],
        format_func=lambda value: _translate(
            language,
            "investor" if value == "INVESTOR" else "analyst",
        ),
        key="mode_selector",
    )
    st.title(_translate(language, "title"))
    latest = _load_market_freshness()
    latest_text = (
        latest.astimezone(CAIRO_TZ).strftime("%Y-%m-%d %H:%M")
        if latest is not None
        else _translate(language, "unavailable")
    )
    st.badge(
        f"{_translate(language, 'freshness')} · "
        f"{_translate(language, 'latest_candle')}: {latest_text}",
        color="blue",
        icon=":material/schedule:",
    )
    if mode_label == "INVESTOR":
        _render_investor_mode(language)
    else:
        _render_analyst_mode(language)


if __name__ == "__main__":
    main()
