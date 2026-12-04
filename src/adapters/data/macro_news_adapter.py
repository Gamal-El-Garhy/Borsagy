import logging
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit
from xml.etree import ElementTree

import requests

from ...domain.models import GeopoliticalAlert
from ...domain.ports import INewsProvider
from ...domain.watchlist import STARTER_STOCKS, STARTER_TICKERS


class MacroNewsAdapter(INewsProvider):
    DEFAULT_FEEDS = (
        "https://www.aljazeera.com/xml/rss/all.xml",
        "https://feeds.bbci.co.uk/news/business/rss.xml",
    )
    KEYWORD_SECTORS: dict[str, tuple[str, ...]] = {
        "usd/egp": ("Financial Services", "Banking", "Chemicals"),
        "dollar": ("Financial Services", "Banking", "Chemicals"),
        "gas": ("Energy", "Chemicals", "Industrial"),
        "natural gas": ("Energy", "Chemicals", "Industrial"),
        "red sea": ("Transportation", "Industrial", "Chemicals"),
        "suez": ("Transportation", "Industrial", "Chemicals"),
        "aluminum": ("Industrial", "Construction"),
        "fertilizer": ("Chemicals",),
        "fertilizers": ("Chemicals",),
        "interest rate": ("Banking", "Financial Services", "Real Estate"),
        "interest rates": ("Banking", "Financial Services", "Real Estate"),
        "pharma": ("Healthcare and Pharmaceuticals",),
        "pharmaceutical": ("Healthcare and Pharmaceuticals",),
    }

    def __init__(
        self,
        feeds: Sequence[str] | None = None,
        timeout: float = 8.0,
        max_retries: int = 2,
    ) -> None:
        if timeout <= 0 or max_retries < 0:
            raise ValueError("timeout must be positive and max_retries non-negative")
        self.feeds = tuple(feeds or self.DEFAULT_FEEDS)
        self.timeout = timeout
        self.max_retries = max_retries

    def fetch(
        self,
        topics: Sequence[str],
        as_of: datetime,
    ) -> Sequence[GeopoliticalAlert]:
        alerts_by_ticker: dict[str, GeopoliticalAlert] = {}
        seen_titles: set[str] = set()
        seen_links: set[str] = set()
        normalized_topics = tuple(topic.strip().casefold() for topic in topics if topic.strip())
        requested_tickers = {
            topic.upper() for topic in topics if topic.upper() in STARTER_TICKERS
        }
        requested_sectors = {
            stock.sector.casefold()
            for stock in STARTER_STOCKS
            if stock.sector.casefold() in normalized_topics
        }
        topic_terms = tuple(
            topic
            for topic in normalized_topics
            if topic.upper() not in STARTER_TICKERS and topic not in requested_sectors
        )

        for feed_url in self.feeds:
            content = self._download_feed(feed_url)
            if content is None:
                continue
            try:
                root = ElementTree.fromstring(content)
            except ElementTree.ParseError as exc:
                logging.warning("Unable to parse RSS feed %s: %s", feed_url, exc)
                continue

            for item in root.findall(".//item"):
                title = self._text(item, "title")
                link = self._text(item, "link")
                description = self._text(item, "description")
                text = f"{title} {description}".casefold()
                scores = self._score_sectors(text)
                if not scores:
                    continue
                if topic_terms and not any(topic in text for topic in topic_terms):
                    continue

                published_at = self._parse_date(self._text(item, "pubDate"))
                if published_at is not None and published_at > self._as_utc(as_of):
                    continue

                title_key = self._normalize_title(title)
                link_key = self._normalize_link(link)
                if (title_key and title_key in seen_titles) or (
                    link_key and link_key in seen_links
                ):
                    continue
                if title_key:
                    seen_titles.add(title_key)
                if link_key:
                    seen_links.add(link_key)

                for alert in self._create_alerts(scores, title):
                    if requested_tickers and alert.ticker not in requested_tickers:
                        continue
                    stock_sector = next(
                        stock.sector.casefold()
                        for stock in STARTER_STOCKS
                        if stock.ticker == alert.ticker
                    )
                    if requested_sectors and stock_sector not in requested_sectors:
                        continue
                    self._merge_alert(alerts_by_ticker, alert)

        return list(alerts_by_ticker.values())

    def _download_feed(self, feed_url: str) -> bytes | None:
        for attempt in range(self.max_retries + 1):
            try:
                response = requests.get(feed_url, timeout=self.timeout)
                response.raise_for_status()
                return response.content
            except (requests.Timeout, requests.ConnectionError) as exc:
                if attempt < self.max_retries:
                    logging.info(
                        "Retrying transient RSS request failure for %s (%d/%d): %s",
                        feed_url,
                        attempt + 1,
                        self.max_retries,
                        exc,
                    )
                    continue
                logging.warning("Unable to fetch RSS feed %s: %s", feed_url, exc)
            except requests.HTTPError as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                if (
                    status_code is not None
                    and (status_code == 429 or status_code >= 500)
                    and attempt < self.max_retries
                ):
                    logging.info(
                        "Retrying transient HTTP error for RSS feed %s (%d/%d): %s",
                        feed_url,
                        attempt + 1,
                        self.max_retries,
                        exc,
                    )
                    continue
                logging.warning("Unable to fetch RSS feed %s: %s", feed_url, exc)
                return None
            except requests.RequestException as exc:
                logging.warning("Unable to fetch RSS feed %s: %s", feed_url, exc)
                return None
        return None

    @classmethod
    def _score_sectors(cls, text: str) -> dict[str, float]:
        scores: dict[str, float] = {}
        for keyword, sectors in cls.KEYWORD_SECTORS.items():
            if keyword in text:
                for sector in sectors:
                    scores[sector] = min(1.0, scores.get(sector, 0.0) + 0.5)
        return scores

    @staticmethod
    def _create_alerts(
        scores: dict[str, float],
        rationale: str,
    ) -> list[GeopoliticalAlert]:
        return [
            GeopoliticalAlert(
                ticker=stock.ticker,
                high_risk=scores.get(stock.sector, 0.0) >= 0.5,
                rationale=rationale,
            )
            for stock in STARTER_STOCKS
            if stock.sector in scores
        ]

    @staticmethod
    def _merge_alert(
        alerts: dict[str, GeopoliticalAlert],
        incoming: GeopoliticalAlert,
    ) -> None:
        existing = alerts.get(incoming.ticker)
        if existing is None:
            alerts[incoming.ticker] = incoming
            return
        rationale = existing.rationale
        if incoming.rationale and incoming.rationale not in rationale:
            rationale = f"{rationale}; {incoming.rationale}" if rationale else incoming.rationale
        alerts[incoming.ticker] = GeopoliticalAlert(
            ticker=incoming.ticker,
            high_risk=existing.high_risk or incoming.high_risk,
            rationale=rationale,
        )

    @staticmethod
    def _text(item: ElementTree.Element, tag: str) -> str:
        node = item.find(tag)
        return node.text.strip() if node is not None and node.text else ""

    @staticmethod
    def _normalize_title(title: str) -> str:
        return re.sub(r"\W+", " ", title.casefold()).strip()

    @staticmethod
    def _normalize_link(link: str) -> str:
        if not link:
            return ""
        parts = urlsplit(link.strip())
        if not parts.scheme and not parts.netloc:
            return link.casefold().rstrip("/")
        return urlunsplit(
            (
                parts.scheme.casefold(),
                parts.netloc.casefold(),
                parts.path.rstrip("/").casefold(),
                "",
                "",
            )
        )

    @staticmethod
    def _parse_date(value: str) -> datetime | None:
        if not value:
            return None
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
