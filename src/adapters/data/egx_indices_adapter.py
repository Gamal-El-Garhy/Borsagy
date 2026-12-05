import logging
import re
from html.parser import HTMLParser
from threading import Lock
from time import monotonic

import httpx

from ...domain.watchlist import (
    EGX30_TICKERS,
    EGX33_SHARIAH_TICKERS,
    EGX70_TICKERS,
    EGX100_TICKERS,
)


class _TableCellParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.cells: list[str] = []
        self._in_cell = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "td":
            self._in_cell = True
            self._parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "td" and self._in_cell:
            self.cells.append(" ".join(self._parts).strip())
            self._in_cell = False

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._parts.append(data.strip())


class EGXIndicesAdapter:
    """Fetch EGX constituent lists and fall back to the verified local catalog."""

    OFFICIAL_URLS = {
        "EGX30": "https://www.egx.com.eg/English/Lists.aspx?type=1",
        "EGX33": "https://www.egx.com.eg/English/Lists.aspx?type=22",
        "EGX70": "https://www.egx.com.eg/en/currentindexconstituntes.aspx?type=16&nav=16",
        "EGX100": "https://www.egx.com.eg/English/Lists.aspx?type=5",
    }
    _NON_TICKER_CELLS = {
        "BUY", "SELL", "EGP", "EGX", "EGX30", "EGX33", "EGX70", "EGX100",
        "NAME", "CODE", "SYMBOL", "TICKER", "COMPANY", "CONSTITUENT",
        "CONSTITUENTS", "INDEX", "CHANGE", "PRICE", "VOLUME", "WEIGHT",
    }

    def __init__(
        self,
        timeout: float = 8.0,
        client: httpx.Client | None = None,
        cache_ttl: float = 900.0,
    ) -> None:
        if cache_ttl < 0:
            raise ValueError("cache_ttl must not be negative")
        self.timeout = timeout
        self.client = client
        self.cache_ttl = cache_ttl
        self._cache: dict[str, tuple[float, tuple[str, ...]]] = {}
        self._cache_lock = Lock()

    @staticmethod
    def _canonical(ticker: str) -> str:
        normalized = ticker.strip().upper()
        if not normalized:
            return ""
        if "." not in normalized:
            normalized += ".CA"
        return normalized

    @classmethod
    def parse_html(cls, html: str) -> tuple[str, ...]:
        """Parse official EGX HTML without relying on a vendor-specific DOM."""
        parser = _TableCellParser()
        parser.feed(html)
        parsed: list[str] = []
        for cell in parser.cells:
            candidate = cell.strip().upper()
            if not re.fullmatch(r"[A-Z][A-Z0-9]{1,7}(?:\.CA)?", candidate):
                continue
            if candidate.removesuffix(".CA") in cls._NON_TICKER_CELLS:
                continue
            ticker = cls._canonical(candidate)
            if ticker and ticker not in parsed:
                parsed.append(ticker)
        return tuple(parsed)

    def fetch(self, index: str) -> tuple[str, ...]:
        tag = index.upper()
        if tag not in self.OFFICIAL_URLS:
            return ()
        with self._cache_lock:
            cached = self._cache.get(tag)
            now = monotonic()
            if cached is not None and now - cached[0] < self.cache_ttl:
                return cached[1]
        result = self._fetch_uncached(tag)
        with self._cache_lock:
            cached = self._cache.get(tag)
            if cached is not None and monotonic() - cached[0] < self.cache_ttl:
                return cached[1]
            self._cache[tag] = (monotonic(), result)
        return result

    def _fetch_uncached(self, tag: str) -> tuple[str, ...]:
        fallback = {
            "EGX30": EGX30_TICKERS,
            "EGX33": EGX33_SHARIAH_TICKERS,
            "EGX70": EGX70_TICKERS,
            "EGX100": EGX100_TICKERS,
        }[tag]
        try:
            if self.client is not None:
                response = self.client.get(
                    self.OFFICIAL_URLS[tag],
                    timeout=self.timeout,
                )
            else:
                response = httpx.get(
                    self.OFFICIAL_URLS[tag],
                    timeout=self.timeout,
                )
            response.raise_for_status()
            parsed = self.parse_html(response.text)
            if parsed:
                logging.info("Loaded live %s constituents: %d", tag, len(parsed))
                return parsed
        except Exception as exc:
            logging.warning(
                "EGX %s live constituent fetch failed; using fallback: %s",
                tag,
                exc,
            )
        return fallback

    fetch_constituents = fetch
