import os
from collections.abc import Mapping, Sequence
from typing import Any

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes


class TelegramBotAdapter:
    def __init__(
        self,
        api_base_url: str = "http://api:8000",
        web_dashboard_url: str | None = None,
    ) -> None:
        self.api_base_url = api_base_url.rstrip("/")
        self.web_dashboard_url = web_dashboard_url or os.getenv(
            "WEB_DASHBOARD_URL",
            "http://localhost:8501",
        )

    @staticmethod
    def format_check(advice: Mapping[str, Any], language: str = "EN") -> str:
        if language.upper() == "AR":
            lines = [
                f"السهم: {advice['ticker']}",
                f"الإجراء: {advice['action_code']}",
                f"صافي الربح/الخسارة: {float(advice['net_pnl_pct']):.2f}%",
                f"الحالة الشرعية: {advice['shariah_status']}",
            ]
            warnings = advice.get("warning_banners", [])
            lines.extend(
                TelegramBotAdapter._localized_warning(str(warning))
                for warning in warnings
            )
            return "\n".join(lines)
        lines = [
            f"Ticker: {advice['ticker']}",
            f"Action: {advice['action_code']}",
            f"Net P&L: {float(advice['net_pnl_pct']):.2f}%",
            f"Shariah: {advice['shariah_status']}",
        ]
        warnings = advice.get("warning_banners", [])
        lines.extend(str(warning) for warning in warnings)
        return "\n".join(lines)

    @staticmethod
    def format_scan(results: Sequence[Mapping[str, Any]], language: str = "EN") -> str:
        if not results:
            return "لا توجد نتائج مسح." if language.upper() == "AR" else "No scan results."
        lines = []
        for result in results:
            if language.upper() == "AR":
                line = (
                    f"السهم {result['ticker']}: الإشارة {result['direction']} "
                    f"({float(result['confidence']):.0%}) — الحالة الشرعية "
                    f"{result['shariah_status']}"
                )
            else:
                line = (
                    f"{result['ticker']}: {result['direction']} "
                    f"({float(result['confidence']):.0%}) — {result['shariah_status']}"
                )
            warnings = result.get("warning_banners", [])
            if warnings:
                line += " | " + ", ".join(
                    TelegramBotAdapter._localized_warning(str(warning))
                    if language.upper() == "AR"
                    else str(warning)
                    for warning in warnings
                )
            lines.append(line)
        return "\n".join(lines)

    def format_daily_summary(
        self,
        summary: Mapping[str, Any],
        language: str = "EN",
    ) -> str:
        warnings = summary.get("concentration_warnings", [])
        if language.upper() == "AR":
            lines = [
                "ملخص المحفظة بعد إغلاق السوق",
                f"القيمة السوقية: {float(summary['total_market_value']):,.2f} جنيه",
                f"صافي الربح/الخسارة: {float(summary['net_pnl_egp']):,.2f} جنيه",
                f"لوحة التحكم: {self.web_dashboard_url}",
            ]
        else:
            lines = [
                "Post-close portfolio summary",
                f"Market value: EGP {float(summary['total_market_value']):,.2f}",
                f"Net P&L: EGP {float(summary['net_pnl_egp']):,.2f}",
                f"Dashboard: {self.web_dashboard_url}",
            ]
        lines.extend(
            TelegramBotAdapter._localized_warning(str(warning))
            if language.upper() == "AR"
            else str(warning)
            for warning in warnings
        )
        return "\n".join(lines)

    @staticmethod
    def _localized_warning(warning: str) -> str:
        if warning.startswith("RED: GEOPOLITICAL HIGH RISK"):
            return warning.replace(
                "RED: GEOPOLITICAL HIGH RISK",
                "تحذير أحمر: مخاطر جيوسياسية مرتفعة",
                1,
            )
        return warning

    async def _api_get(self, path: str) -> Any:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(f"{self.api_base_url}{path}")
            response.raise_for_status()
            return response.json()

    async def _api_post(self, path: str, payload: Mapping[str, Any]) -> Any:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(f"{self.api_base_url}{path}", json=payload)
            response.raise_for_status()
            return response.json()

    @staticmethod
    def _language(update: Update) -> str:
        language_code = (
            update.effective_user.language_code
            if update.effective_user is not None
            else None
        )
        return "AR" if language_code and language_code.lower().startswith("ar") else "EN"

    async def _start(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if update.message is None:
            return
        if self._language(update) == "AR":
            await update.message.reply_text(
                f"مرحباً بك في بورصجي. استخدم /scan أو /status أو /check TMGH.CA 100\n"
                f"{self.web_dashboard_url}"
            )
        else:
            await update.message.reply_text(
                f"Welcome to Borsagy. Use /scan, /status, or /check TMGH.CA 100\n"
                f"{self.web_dashboard_url}"
            )

    async def _scan(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if update.message is None:
            return
        try:
            results = await self._api_get("/scan")
        except httpx.HTTPError:
            await update.message.reply_text("Scan service is temporarily unavailable.")
            return
        await update.message.reply_text(
            self.format_scan(results, self._language(update))
        )

    async def _status(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if update.message is None:
            return
        try:
            summary = await self._api_get("/portfolio")
        except httpx.HTTPError:
            await update.message.reply_text("Portfolio service is temporarily unavailable.")
            return
        await update.message.reply_text(
            self.format_daily_summary(
                summary,
                self._language(update),
            )
        )

    async def _check(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if update.message is None:
            return
        arguments = context.args or []
        if len(arguments) != 2:
            await update.message.reply_text(
                "الاستخدام: /check TMGH.CA 100"
                if self._language(update) == "AR"
                else "Usage: /check TMGH.CA 100"
            )
            return
        ticker, entry_text = arguments
        try:
            entry_price = float(entry_text)
            response = await self._api_post(
                "/advise",
                {"ticker": ticker, "entry_price": entry_price},
            )
        except ValueError:
            await update.message.reply_text("Entry price must be numeric.")
            return
        except httpx.HTTPError:
            await update.message.reply_text("Position advisor is temporarily unavailable.")
            return
        await update.message.reply_text(
            self.format_check(
                response,
                self._language(update),
            )
        )

    def build_application(
        self,
        token: str | None = None,
    ) -> Application[Any, Any, Any, Any, Any, Any]:
        bot_token = token or os.getenv("TELEGRAM_BOT_TOKEN")
        if not bot_token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN must be configured")
        application = Application.builder().token(bot_token).build()
        application.add_handler(CommandHandler("start", self._start))
        application.add_handler(CommandHandler("scan", self._scan))
        application.add_handler(CommandHandler("status", self._status))
        application.add_handler(CommandHandler("check", self._check))
        return application


def main() -> None:
    TelegramBotAdapter().build_application().run_polling()


if __name__ == "__main__":
    main()
